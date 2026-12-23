from datetime import UTC, datetime

import pytest

from pakka.contracts.order import Address, Order
from pakka.stores.orders import LocalOrderStore, OrderStore

ORDER = Order(
    id="gid://shopify/Order/1",
    number="1001",
    created_at=datetime(2026, 12, 23, tzinfo=UTC),
    phone="+919000000001",
    financial_status="PAID",
    fulfillment_status="UNFULFILLED",
    total_paise=20000,
    tags=["vip"],
    note="Gift wrap",
)


@pytest.fixture
def store() -> OrderStore:
    return LocalOrderStore([ORDER])


def test_get_order_by_number(store: OrderStore) -> None:
    assert store.get_order("1001") == ORDER
    assert store.get_order("9999") is None


@pytest.mark.parametrize("number", ["#1001", "1001 OR name:*", "", "१००१"])
def test_get_order_rejects_non_digits(store: OrderStore, number: str) -> None:
    with pytest.raises(ValueError):
        store.get_order(number)


def test_add_tag_is_idempotent(store: OrderStore) -> None:
    store.add_tag(ORDER.id, "pakka")
    assert store.add_tag(ORDER.id, "pakka").tags == ["vip", "pakka"]


def test_add_note_appends(store: OrderStore) -> None:
    assert store.add_note(ORDER.id, "COD confirmed").note == "Gift wrap\nCOD confirmed"


def test_update_address(store: OrderStore) -> None:
    address = Address(address1="1 Test Road", city="Pune", zip="411001")
    store.update_address(ORDER.id, address)
    assert store.get_order("1001") == ORDER.model_copy(
        update={"shipping_address": address}
    )
