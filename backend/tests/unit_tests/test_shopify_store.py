import json
from copy import deepcopy
from typing import Any

import pytest

from pakka.contracts.order import Address
from pakka.stores import shopify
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
    "currentTotalPriceSet": {"shopMoney": {"amount": "499.5", "currencyCode": "INR"}},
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


class FakeShopify:
    """Stands in for pakka.http.http: answers the token call, then GraphQL replies in order."""

    def __init__(self, *replies: dict[str, Any]) -> None:
        self.replies = list(replies)
        self.token_calls = 0
        self.sent: list[dict[str, Any]] = []  # GraphQL variables of each request

    def __call__(self, url: str, **kwargs: Any) -> bytes:
        if url.endswith("/admin/oauth/access_token"):
            self.token_calls += 1
            return json.dumps({"access_token": "t", "expires_in": 86399}).encode()
        self.sent.append(json.loads(kwargs["body"])["variables"])
        return json.dumps(self.replies.pop(0)).encode()


def updated(node: dict[str, Any]) -> dict[str, Any]:
    return {"data": {"orderUpdate": {"order": node, "userErrors": []}}}


def fake_store(
    monkeypatch: pytest.MonkeyPatch, *replies: dict[str, Any]
) -> tuple[ShopifyOrderStore, FakeShopify]:
    fake = FakeShopify(*replies)
    monkeypatch.setattr(shopify, "http", fake)
    return ShopifyOrderStore("shop.invalid", "id", "secret"), fake


def test_update_address_sends_mailing_address_input(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store, fake = fake_store(monkeypatch, updated(NODE))
    store.update_address(
        NODE["id"],
        Address(address1="2 New Road", province_code="MH", country_code="IN"),
    )
    shipping = fake.sent[0]["input"]["shippingAddress"]
    assert shipping["address1"] == "2 New Road"
    assert shipping["provinceCode"] == "MH"
    assert shipping["countryCode"] == "IN"
    assert shipping["firstName"] is None  # whole address replaced


def test_add_note_appends_and_reuses_token(monkeypatch: pytest.MonkeyPatch) -> None:
    store, fake = fake_store(
        monkeypatch, {"data": {"order": {"note": "Gift wrap"}}}, updated(NODE)
    )
    store.add_note(NODE["id"], "COD confirmed")
    assert fake.sent[1]["input"]["note"] == "Gift wrap\nCOD confirmed"
    assert fake.token_calls == 1


def test_user_errors_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    rejected = {"data": {"tagsAdd": {"node": None, "userErrors": [{"message": "no"}]}}}
    store, _ = fake_store(monkeypatch, rejected)
    with pytest.raises(RuntimeError, match="tagsAdd failed"):
        store.add_tag(NODE["id"], "pakka")


def test_get_order_keeps_only_the_exact_number(monkeypatch: pytest.MonkeyPatch) -> None:
    near = deepcopy(NODE) | {"id": "gid://shopify/Order/2", "name": "#10010"}
    store, _ = fake_store(
        monkeypatch,
        {"data": {"orders": {"nodes": [near, NODE]}}},
        {"data": {"orders": {"nodes": [near]}}},
    )
    order = store.get_order("1001")
    assert order is not None and order.id == NODE["id"]
    assert store.get_order("1001") is None  # a near match is never someone's order
