from functools import lru_cache

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        extra="ignore",
    )

    database_url: str
    redis_url: str
    jwt_secret: str
    admin_api_key: str
    target_api_url: str
    weather_api_base: str = "https://wttr.in"
    jokes_api_base: str = "https://official-joke-api.appspot.com"
    proxy_timeout_seconds: float = 30.0


@lru_cache
def get_settings() -> Settings:
    return Settings()


def clear_settings_cache() -> None:
    get_settings.cache_clear()
