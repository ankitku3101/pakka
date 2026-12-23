from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from pakka.contracts.order import Address, Fulfillment, Order
from pakka.contracts.tools import (
    CodOutcomeArgs,
    GetOrderStatusArgs,
    OrderNumberArgs,
    ReturnRequestArgs,
    UpdateAddressArgs,
)
from pakka.stores.orders import LocalOrderStore
from pakka.tools.orders import (
    check_return_eligibility,
    create_return_request,
    get_order_status,
    set_cod_outcome,
    update_address,
)

NOW = datetime(2026, 12, 5, 6, tzinfo=UTC)

ORDER = Order(
    id="gid://shopify/Order/1",
    number="1001",
    created_at=datetime(2026, 11, 28, tzinfo=UTC),
    phone="+91 90000 01234",
    financial_status="PENDING",
    fulfillment_status="FULFILLED",
    fulfillments=[
        Fulfillment(status="DELIVERED", delivered_at=datetime(2026, 12, 1, tzinfo=UTC))
    ],
    payment_gateways=["Cash on Delivery (COD)"],
    total_paise=49900,
    note="Leave at the gate",
    shipping_address=Address(
        first_name="Test",
        address1="1 Test Road",
        city="Pune",
        province_code="MH",
        zip="411001",
        country_code="IN",
        phone="+919000005678",
    ),
)


@pytest.fixture
def store() -> LocalOrderStore:
    return LocalOrderStore([ORDER])


@pytest.mark.parametrize("last4", ["1234", "5678"])  # order phone, shipping phone
def test_get_order_status_with_either_phone(store: LocalOrderStore, last4: str) -> None:
    status = get_order_status(
        store, GetOrderStatusArgs(number="1001", phone_last4=last4)
    )
    assert status is not None
    assert status.cash_on_delivery and status.total_paise == 49900
    assert status.deliveries[0].status == "DELIVERED"
    assert "phone" not in status.model_dump() and "address" not in str(status)


def test_get_order_status_times_are_in_ist(store: LocalOrderStore) -> None:
    status = get_order_status(
        store, GetOrderStatusArgs(number="1001", phone_last4="1234")
    )
    assert status is not None
    json = status.model_dump(mode="json")
    assert json["created_at"] == "2026-11-28T05:30:00+05:30"
    assert json["deliveries"][0]["delivered_at"] == "2026-12-01T05:30:00+05:30"


@pytest.mark.parametrize(("number", "last4"), [("1001", "0000"), ("9999", "1234")])
def test_wrong_phone_and_unknown_order_look_the_same(
    store: LocalOrderStore, number: str, last4: str
) -> None:
    assert (
        get_order_status(store, GetOrderStatusArgs(number=number, phone_last4=last4))
        is None
    )


def test_order_without_any_phone_never_matches() -> None:
    no_phone = ORDER.model_copy(update={"phone": None, "shipping_address": None})
    args = GetOrderStatusArgs(number="1001", phone_last4="1234")
    assert get_order_status(LocalOrderStore([no_phone]), args) is None


@pytest.mark.parametrize(
    "args",
    [
        {"number": "#1001", "phone_last4": "1234"},
        {"number": "1001", "phone_last4": "123"},
        {"number": "1001", "phone_last4": "12345"},
        {"number": "1001", "phone_last4": "12a4"},
        {"number": "1001", "phone_last4": "१२३४"},  # Devanagari digits
        {"number": "१००१", "phone_last4": "1234"},
    ],
)
def test_get_order_status_args_are_validated(args: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        GetOrderStatusArgs.model_validate(args)


def test_check_return_eligibility(store: LocalOrderStore) -> None:
    decision = check_return_eligibility(store, OrderNumberArgs(number="1001"), NOW)
    assert decision.allowed and decision.reasons == ["return_window_open"]


def test_check_return_eligibility_unknown_order(store: LocalOrderStore) -> None:
    with pytest.raises(LookupError):
        check_return_eligibility(store, OrderNumberArgs(number="9999"), NOW)


def test_create_return_request_tags_and_keeps_the_merchant_note(
    store: LocalOrderStore,
) -> None:
    result = create_return_request(
        store, ReturnRequestArgs(number="1001", reason="Wrong size")
    )
    assert result.tags == ["pakka:return-requested"]
    assert store.orders[ORDER.id].note == (
        "Leave at the gate\nPakka: return requested. Reason: Wrong size"
    )


def test_update_address_changes_only_what_the_caller_said(
    store: LocalOrderStore,
) -> None:
    update_address(store, UpdateAddressArgs(number="1001", address1="2 New Road"))
    assert ORDER.shipping_address is not None
    assert store.orders[ORDER.id].shipping_address == ORDER.shipping_address.model_copy(
        update={"address1": "2 New Road"}
    )


def test_update_address_without_an_old_address_defaults_to_india() -> None:
    store = LocalOrderStore([ORDER.model_copy(update={"shipping_address": None})])
    update_address(store, UpdateAddressArgs(number="1001", zip="560001"))
    assert store.orders[ORDER.id].shipping_address == Address(
        zip="560001", country_code="IN"
    )


@pytest.mark.parametrize(
    "args",
    [
        {"number": "1001"},  # nothing to change
        {"number": "1001", "zip": "41100"},
        {"number": "1001", "zip": "011001"},  # PIN codes never start with 0
        {"number": "1001", "zip": "४११००१"},
        {"number": "1001", "province_code": "Maharashtra"},
        {"number": "1001", "address1": ""},
    ],
)
def test_update_address_args_are_validated(args: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        UpdateAddressArgs.model_validate(args)


@pytest.mark.parametrize(
    "outcome", ["confirmed", "address-changed", "cancelled", "suspicious"]
)
def test_set_cod_outcome(store: LocalOrderStore, outcome: str) -> None:
    result = set_cod_outcome(
        store, CodOutcomeArgs.model_validate({"number": "1001", "outcome": outcome})
    )
    assert result.tags == [f"pakka:{outcome}"]
    assert store.orders[ORDER.id].note == (
        f"Leave at the gate\nPakka: COD confirmation call outcome: {outcome}"
    )


def test_set_cod_outcome_rejects_unknown_outcomes() -> None:
    with pytest.raises(ValidationError):
        CodOutcomeArgs.model_validate({"number": "1001", "outcome": "maybe"})


def test_write_tools_on_unknown_order(store: LocalOrderStore) -> None:
    with pytest.raises(LookupError):
        create_return_request(store, ReturnRequestArgs(number="9999", reason="x"))


class NoteFailsOnce(LocalOrderStore):
    failed = False

    def add_note(self, order_id: str, note: str) -> Order:
        if not self.failed:
            self.failed = True
            raise ConnectionError("Shopify timed out")
        return super().add_note(order_id, note)


def test_retry_after_a_failed_note_writes_tag_and_note_once() -> None:
    store = NoteFailsOnce([ORDER])
    args = CodOutcomeArgs(number="1001", outcome="confirmed")
    with pytest.raises(ConnectionError):
        set_cod_outcome(store, args)
    assert store.orders[ORDER.id].tags == ["pakka:confirmed"]  # tag landed first
    set_cod_outcome(store, args)
    order = store.orders[ORDER.id]
    assert order.tags == ["pakka:confirmed"]
    assert (
        order.note
        == "Leave at the gate\nPakka: COD confirmation call outcome: confirmed"
    )
