"""OrderStore over the Shopify Admin GraphQL API (client-credentials app on the dev store)."""

import json
import time
import urllib.parse
from decimal import Decimal
from typing import Any

from pydantic.alias_generators import to_camel

from pakka.contracts.order import Address, Order
from pakka.http import http
from pakka.stores.orders import check_number

SHOPIFY_API_VERSION = "2026-10"

# Address field name -> Shopify MailingAddress(Input) field name
ADDRESS_FIELDS = {name: to_camel(name) for name in Address.model_fields}

ORDER_FIELDS = """
id name createdAt phone displayFinancialStatus displayFulfillmentStatus
fulfillments(first: 10) { displayStatus estimatedDeliveryAt deliveredAt }
paymentGatewayNames
currentTotalPriceSet { shopMoney { amount currencyCode } }
tags note
shippingAddress {
  firstName lastName address1 address2 city provinceCode zip countryCode: countryCodeV2 phone
}
"""


def to_paise(money: dict[str, str]) -> int:
    if money["currencyCode"] != "INR":
        raise ValueError(f"expected INR, got {money['currencyCode']}")
    paise = Decimal(money["amount"]) * 100
    if paise != paise.to_integral_value():
        raise ValueError(f"amount {money['amount']} is not a whole number of paise")
    return int(paise)


def order_from_node(node: dict[str, Any]) -> Order:
    address = node["shippingAddress"]
    return Order.model_validate(
        {
            "id": node["id"],
            "number": node["name"].removeprefix("#"),
            "created_at": node["createdAt"],
            "phone": node["phone"] or (address or {}).get("phone"),
            "financial_status": node["displayFinancialStatus"],
            "fulfillment_status": node["displayFulfillmentStatus"],
            "fulfillments": [
                {
                    "status": f["displayStatus"],
                    "estimated_delivery_at": f["estimatedDeliveryAt"],
                    "delivered_at": f["deliveredAt"],
                }
                for f in node["fulfillments"]
            ],
            "payment_gateways": node["paymentGatewayNames"],
            "total_paise": to_paise(node["currentTotalPriceSet"]["shopMoney"]),
            "tags": node["tags"],
            "note": node["note"],
            "shipping_address": address
            and {name: address[camel] for name, camel in ADDRESS_FIELDS.items()},
        }
    )


class ShopifyOrderStore:
    def __init__(self, domain: str, client_id: str, client_secret: str) -> None:
        self.base = f"https://{domain}"
        self.client_id = client_id
        self.client_secret = client_secret
        self._token = ""
        self._token_expires = 0.0

    def _access_token(self) -> str:
        if time.monotonic() >= self._token_expires:
            form = urllib.parse.urlencode(
                {
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                }
            ).encode()
            reply = json.loads(
                http(f"{self.base}/admin/oauth/access_token", method="POST", body=form)
            )
            self._token = reply["access_token"]
            # renew a minute early so a token never expires mid-request
            self._token_expires = time.monotonic() + reply["expires_in"] - 60
        return self._token

    def _graphql(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        result = json.loads(
            http(
                f"{self.base}/admin/api/{SHOPIFY_API_VERSION}/graphql.json",
                method="POST",
                headers={
                    "X-Shopify-Access-Token": self._access_token(),
                    "Content-Type": "application/json",
                },
                body=json.dumps({"query": query, "variables": variables}).encode(),
            )
        )
        if result.get("errors"):
            raise RuntimeError(f"Shopify GraphQL errors: {result['errors']}")
        data: dict[str, Any] = result["data"]
        return data

    def _mutate(
        self, mutation: str, variables: dict[str, Any], field: str, key: str
    ) -> Order:
        payload = self._graphql(mutation, variables)[field]
        if payload["userErrors"]:
            raise RuntimeError(f"Shopify {field} failed: {payload['userErrors']}")
        return order_from_node(payload[key])

    def get_order(self, number: str) -> Order | None:
        check_number(number)
        query = (
            "query($q: String!) { orders(first: 5, query: $q) { nodes {"
            + ORDER_FIELDS
            + "} } }"
        )
        nodes = self._graphql(query, {"q": f"name:{number}"})["orders"]["nodes"]
        # search can be fuzzy; only an exact name match counts
        return next(
            (order_from_node(n) for n in nodes if n["name"] == f"#{number}"), None
        )

    def add_tag(self, order_id: str, tag: str) -> Order:
        mutation = (
            "mutation($id: ID!, $tags: [String!]!) { tagsAdd(id: $id, tags: $tags) {"
            " node { ... on Order {" + ORDER_FIELDS + "} } userErrors { message } } }"
        )
        return self._mutate(
            mutation, {"id": order_id, "tags": [tag]}, "tagsAdd", "node"
        )

    def _update(self, order_input: dict[str, Any]) -> Order:
        mutation = (
            "mutation($input: OrderInput!) { orderUpdate(input: $input) {"
            " order {" + ORDER_FIELDS + "} userErrors { message } } }"
        )
        return self._mutate(mutation, {"input": order_input}, "orderUpdate", "order")

    def add_note(self, order_id: str, note: str) -> Order:
        # shortcut: read-then-write, so a merchant edit in between is lost; fine at demo volume
        query = "query($id: ID!) { order(id: $id) { note } }"
        old = self._graphql(query, {"id": order_id})["order"]["note"]
        return self._update({"id": order_id, "note": f"{old}\n{note}" if old else note})

    def update_address(self, order_id: str, address: Address) -> Order:
        shipping = {
            camel: getattr(address, name) for name, camel in ADDRESS_FIELDS.items()
        }
        return self._update({"id": order_id, "shippingAddress": shipping})
