"""Reads and tags a real dev-store order, replayed from tests/cassettes/.

Re-record (live Shopify; ask first): first remove the pakka-test tag from the order in Shopify
admin, then from backend/ with DATABASE_URL set as make sets it:
uv run pytest tests/integration_tests/test_shopify_order_store.py --record-mode=rewrite
Without every Settings env var the store falls back to a placeholder domain and the
recording fails with a DNS error.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from pakka.settings import Settings
from pakka.stores.shopify import ShopifyOrderStore

ORDER_NUMBER = "1001"  # a real test checkout on the dev store
TAG = "pakka-test"


@pytest.fixture(scope="module")
def vcr_cassette_dir() -> str:
    return str(Path(__file__).parents[1] / "cassettes")


# Keys whose values never go into git: the token, and buyer details (placeholders instead).
SCRUB = {
    "access_token": "REDACTED",
    "phone": "+910000000000",
    "firstName": "Test",
    "lastName": "Buyer",
    "address1": "1 Test Road",
    "address2": None,
    "city": "Testpur",
    "provinceCode": "MH",
    "zip": "400001",
}


def scrub(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: SCRUB[k] if k in SCRUB and v is not None else scrub(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [scrub(v) for v in value]
    return value


def scrub_response(response: dict[str, Any]) -> dict[str, Any]:
    response["headers"] = {
        k: v for k, v in response["headers"].items() if k.lower() != "set-cookie"
    }
    body = response["body"]["string"]
    response["body"]["string"] = json.dumps(scrub(json.loads(body))).encode()
    return response


@pytest.fixture(scope="module")
def vcr_config() -> dict[str, Any]:
    return {
        "filter_headers": ["X-Shopify-Access-Token"],
        "filter_post_data_parameters": ["client_id", "client_secret"],
        "before_record_response": scrub_response,
        "decode_compressed_response": True,
        # not the host: the store domain differs on replay (CI has no Shopify env vars)
        "match_on": ["method", "path", "body"],
    }


@pytest.fixture
def store() -> ShopifyOrderStore:
    try:
        s = Settings()
    except ValidationError:  # CI: no keys, the cassette answers every request
        return ShopifyOrderStore("replay.invalid", "id", "secret")
    return ShopifyOrderStore(
        s.shopify_store_domain,
        s.shopify_client_id,
        s.shopify_client_secret.get_secret_value(),
    )


@pytest.mark.vcr
def test_read_and_tag_real_order(store: ShopifyOrderStore) -> None:
    order = store.get_order(ORDER_NUMBER)
    assert order is not None and order.number == ORDER_NUMBER
    assert order.phone, "needs protected customer data access on the app"
    assert TAG not in order.tags, (
        f"remove the {TAG} tag in Shopify admin, then re-record"
    )
    assert TAG in store.add_tag(order.id, TAG).tags
