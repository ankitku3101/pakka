from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# repo-root .env for local runs; absent in the Docker image, where compose passes env vars
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class DbSettings(BaseSettings):
    """Just the database, for processes that need nothing else (migrations, DB tests)."""

    # hide_input_in_errors: a startup error must never echo a key into logs
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, extra="ignore", hide_input_in_errors=True
    )

    database_url: str


class Settings(DbSettings):
    """Every env var the backend needs. Missing one raises at startup."""

    livekit_url: str
    livekit_api_key: str
    livekit_api_secret: SecretStr
    gemini_api_key: SecretStr
    groq_api_key: SecretStr
    sarvam_api_key: SecretStr
    shopify_store_domain: str  # e.g. pakka-dev.myshopify.com
    shopify_client_id: str
    shopify_client_secret: SecretStr
    razorpay_key_id: str
    razorpay_key_secret: SecretStr

    @field_validator("razorpay_key_id")
    @classmethod
    def razorpay_test_mode_only(cls, value: str) -> str:
        if not value.startswith("rzp_test_"):
            raise ValueError(
                "must be a Razorpay test key (rzp_test_...); live keys are never allowed"
            )
        return value
