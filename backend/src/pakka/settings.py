from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Every env var the backend needs. Missing one raises at startup."""

    database_url: str
