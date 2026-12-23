from copy import deepcopy
from typing import Any

import pytest

from pakka.contracts.order import Address
from pakka.stores.orders import OrderStore
from pakka.stores.shopify import ShopifyOrderStore, order_from_node, to_paise

# A hand-written Admin API order node in the shape ORDER_FIELDS asks for (test fixture).
NODE: dict[str, Any] = {
    "id": "gid://shopify/Order/1",
    "name": "#1001",
    "createdAt": "2026-12-23T14:37:00Z",
    "phone": None,
    "displayFinancialStatus": "PENDING",
    "displayFulfillmentStatus": "FULFILLED",
    "fulfillments": [
        {
            "displayStatus": "IN_TRANSIT",
            "estimatedDeliveryAt": "2026-12-27T00:00:00Z",
            "deliveredAt": None,
        }
    ],
    "paymentGatewayNames": ["Cash on Delivery (COD)"],
    "totalPriceSet": {"shopMoney": {"amount": "499.5", "currencyCode": "INR"}},
    "tags": ["vip"],
    "note": None,
    "shippingAddress": {
        "firstName": "Test",
        "lastName": "Buyer",
        "address1": "1 Test Road",
        "address2": None,
        "city": "Pune",
        "provinceCode": "MH",
        "zip": "411001",
        "countryCode": "IN",
        "phone": "+919000000001",
    },
}


def test_order_from_node() -> None:
    order = order_from_node(NODE)
    assert order.number == "1001"
    assert order.phone == "+919000000001"  # falls back to the shipping address phone
    assert order.total_paise == 49950
    assert order.fulfillments[0].status == "IN_TRANSIT"
    assert order.shipping_address == Address(
        first_name="Test",
        last_name="Buyer",
        address1="1 Test Road",
        city="Pune",
        province_code="MH",
        zip="411001",
        country_code="IN",
        phone="+919000000001",
    )


def test_order_without_shipping_address() -> None:
    node = deepcopy(NODE) | {"shippingAddress": None, "phone": "+919000000002"}
    order = order_from_node(node)
    assert order.shipping_address is None
    assert order.phone == "+919000000002"


@pytest.mark.parametrize(
    "money",
    [
        {"amount": "10", "currencyCode": "USD"},
        {"amount": "10.005", "currencyCode": "INR"},
    ],
)
def test_to_paise_rejects(money: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        to_paise(money)


def test_get_order_rejects_non_digits_before_any_request() -> None:
    store: OrderStore = ShopifyOrderStore("unused.invalid", "id", "secret")
    with pytest.raises(ValueError):
        store.get_order("1001 OR name:*")
