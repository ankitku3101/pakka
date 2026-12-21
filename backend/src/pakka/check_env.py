"""`make check-env`: every env var present, and each service answers a cheap read-only call.

Prints OK/FAIL per service and never prints a key value.
"""

import base64
import hashlib
import hmac
import json
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from urllib.error import HTTPError

import psycopg
from pydantic import ValidationError

from pakka.settings import Settings

SHOPIFY_API_VERSION = "2026-10"
TIMEOUT_S = 10


def http(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
) -> bytes:
    request = urllib.request.Request(
        url, data=body, method=method, headers=headers or {}
    )
    request.add_header(
        "User-Agent", "pakka-check-env"
    )  # some APIs block urllib's default agent
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        body_bytes: bytes = response.read()
        return body_bytes


def livekit_token(api_key: str, api_secret: str, now: int) -> str:
    """A 60 s server token allowed only to list rooms."""
    # shortcut: hand-signed JWT just for this ping; the livekit-api SDK takes over in PLAN 3.1

    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    claims = {"iss": api_key, "nbf": now, "exp": now + 60, "video": {"roomList": True}}
    signing_input = f"{header}.{b64(json.dumps(claims).encode())}"
    signature = hmac.new(
        api_secret.encode(), signing_input.encode(), hashlib.sha256
    ).digest()
    return f"{signing_input}.{b64(signature)}"


def check_postgres(s: Settings) -> None:
    with psycopg.connect(s.database_url, connect_timeout=TIMEOUT_S) as conn:
        conn.execute("SELECT 1")


def check_livekit(s: Settings) -> None:
    base = s.livekit_url.replace("wss://", "https://", 1).replace("ws://", "http://", 1)
    token = livekit_token(
        s.livekit_api_key, s.livekit_api_secret.get_secret_value(), int(time.time())
    )
    http(
        f"{base}/twirp/livekit.RoomService/ListRooms",
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        body=b"{}",
    )


def check_gemini(s: Settings) -> None:
    http(
        "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
        headers={"x-goog-api-key": s.gemini_api_key.get_secret_value()},
    )


def check_groq(s: Settings) -> None:
    http(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {s.groq_api_key.get_secret_value()}"},
    )


def check_sarvam(s: Settings) -> None:
    # Sarvam has no free authenticated endpoint. An empty request is rejected before any
    # work: 403 means a bad key, a 400/422 validation error means the key was accepted.
    try:
        http(
            "https://api.sarvam.ai/translate",
            method="POST",
            headers={
                "api-subscription-key": s.sarvam_api_key.get_secret_value(),
                "Content-Type": "application/json",
            },
            body=b"{}",
        )
    except HTTPError as e:
        if e.code not in (400, 422):
            raise


def check_shopify(s: Settings) -> None:
    shop = f"https://{s.shopify_store_domain}"
    form = urllib.parse.urlencode(
        {
            "grant_type": "client_credentials",
            "client_id": s.shopify_client_id,
            "client_secret": s.shopify_client_secret.get_secret_value(),
        }
    ).encode()
    token = json.loads(
        http(f"{shop}/admin/oauth/access_token", method="POST", body=form)
    )["access_token"]
    result = json.loads(
        http(
            f"{shop}/admin/api/{SHOPIFY_API_VERSION}/graphql.json",
            method="POST",
            headers={
                "X-Shopify-Access-Token": token,
                "Content-Type": "application/json",
            },
            body=json.dumps({"query": "{ shop { name } }"}).encode(),
        )
    )
    if "errors" in result:
        raise RuntimeError(f"GraphQL errors: {result['errors']}")


def check_razorpay(s: Settings) -> None:
    pair = f"{s.razorpay_key_id}:{s.razorpay_key_secret.get_secret_value()}"
    http(
        "https://api.razorpay.com/v1/payments?count=1",
        headers={"Authorization": f"Basic {base64.b64encode(pair.encode()).decode()}"},
    )


CHECKS: dict[str, Callable[[Settings], None]] = {
    "Postgres": check_postgres,
    "LiveKit": check_livekit,
    "Gemini": check_gemini,
    "Groq": check_groq,
    "Sarvam": check_sarvam,
    "Shopify": check_shopify,
    "Razorpay": check_razorpay,
}


def describe(error: ValidationError) -> list[str]:
    """One line per bad env var, without the value that was given."""
    return [f"{str(e['loc'][0]).upper()}: {e['msg']}" for e in error.errors()]


def reason(error: Exception) -> str:
    if isinstance(error, HTTPError):
        return f"HTTP {error.code}: {error.read()[:200].decode(errors='replace')}"
    return f"{type(error).__name__}: {error}"


def main() -> int:
    try:
        settings = Settings()
    except ValidationError as e:
        print("Env vars missing or invalid (see env.example):")
        print("\n".join(f"  {line}" for line in describe(e)))
        return 1
    failed = 0
    for name, check in CHECKS.items():
        try:
            check(settings)
            print(f"OK    {name}")
        except Exception as e:  # noqa: BLE001 - report any failure, keep checking the rest
            print(f"FAIL  {name}: {reason(e)}")
            failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
