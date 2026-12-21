import base64
import hashlib
import hmac
import json

import pytest
from pydantic import ValidationError

from pakka.check_env import describe, livekit_token
from pakka.settings import Settings


def test_livekit_token_is_signed_and_scoped() -> None:
    token = livekit_token("APIkey", "lk-secret", now=1_000)
    header, claims, signature = token.split(".")
    expected = hmac.new(
        b"lk-secret", f"{header}.{claims}".encode(), hashlib.sha256
    ).digest()
    assert base64.urlsafe_b64decode(signature + "==") == expected
    payload = json.loads(base64.urlsafe_b64decode(claims + "=="))
    assert payload == {
        "iss": "APIkey",
        "nbf": 1_000,
        "exp": 1_060,
        "video": {"roomList": True},
    }


def test_describe_names_bad_vars_without_their_values(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in Settings.model_fields:  # a developer's shell may export real keys
        monkeypatch.delenv(name.upper(), raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost/db")
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_live_do_not_print")
    with pytest.raises(ValidationError) as caught:
        Settings(_env_file=None)
    lines = describe(caught.value)
    assert any(line.startswith("GROQ_API_KEY:") for line in lines)
    assert any(line.startswith("RAZORPAY_KEY_ID:") for line in lines)
    assert not any(line.startswith("DATABASE_URL") for line in lines)
    assert "rzp_live_do_not_print" not in "\n".join(lines)
