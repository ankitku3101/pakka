from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from pakka.contracts.order import Address, Fulfillment, Order
from pakka.contracts.tools import GetOrderStatusArgs, OrderNumberArgs
from pakka.stores.orders import LocalOrderStore
from pakka.tools.orders import check_return_eligibility, get_order_status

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
    shipping_address=Address(address1="1 Test Road", phone="+919000005678"),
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
