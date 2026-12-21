import pytest
from pydantic import ValidationError

from pakka.settings import Settings

ENV = {
    "DATABASE_URL": "postgresql://u:p@localhost/db",
    "LIVEKIT_URL": "wss://pakka.livekit.cloud",
    "LIVEKIT_API_KEY": "APIkey",
    "LIVEKIT_API_SECRET": "lk-secret",
    "GEMINI_API_KEY": "gemini-secret",
    "GROQ_API_KEY": "groq-secret",
    "SARVAM_API_KEY": "sarvam-secret",
    "SHOPIFY_STORE_DOMAIN": "pakka-dev.myshopify.com",
    "SHOPIFY_CLIENT_ID": "client-id",
    "SHOPIFY_CLIENT_SECRET": "shopify-secret",
    "RAZORPAY_KEY_ID": "rzp_test_abc",
    "RAZORPAY_KEY_SECRET": "rzp-secret",
}


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name, value in ENV.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


def load() -> Settings:
    return Settings(_env_file=None)  # ignore a developer's real .env


def test_loads_from_env(env: pytest.MonkeyPatch) -> None:
    settings = load()
    assert settings.database_url == "postgresql://u:p@localhost/db"
    assert settings.razorpay_key_secret.get_secret_value() == "rzp-secret"


def test_missing_env_var_fails(env: pytest.MonkeyPatch) -> None:
    env.delenv("DATABASE_URL")
    with pytest.raises(ValidationError, match="database_url"):
        load()


def test_live_razorpay_key_refused(env: pytest.MonkeyPatch) -> None:
    env.setenv("RAZORPAY_KEY_ID", "rzp_live_abc")
    with pytest.raises(ValidationError, match="test key"):
        load()


def test_secrets_hidden_from_repr(env: pytest.MonkeyPatch) -> None:
    assert "rzp-secret" not in repr(load())


def test_startup_error_does_not_echo_secrets(env: pytest.MonkeyPatch) -> None:
    env.delenv("DATABASE_URL")
    with pytest.raises(ValidationError) as caught:
        load()
    assert "secret" not in str(caught.value)
