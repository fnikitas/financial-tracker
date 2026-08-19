"""Настройки приложения из переменных окружения."""

import logging
from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Конфигурация API, Telegram-бота и базы данных."""

    bot_token: Optional[str] = Field(default=None, validation_alias="BOT_TOKEN")
    database_url: str = Field(
        default="sqlite:///./data/finance.db",
        validation_alias="DATABASE_URL",
    )
    api_host: str = Field(default="0.0.0.0", validation_alias="API_HOST")
    api_port: int = Field(default=8000, validation_alias="API_PORT")
    utc_offset_hours: int = Field(
        default=3,
        ge=-12,
        le=14,
        validation_alias="UTC_OFFSET_HOURS",
    )
    log_level: str = Field(default="INFO", validation_alias="LOG_LEVEL")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Вернуть единый объект настроек для текущего процесса."""

    return Settings()


def configure_logging(level: Optional[str] = None) -> None:
    """Настроить стандартное логирование без вывода секретов."""

    configured_level = (level or get_settings().log_level).upper()
    numeric_level = getattr(logging, configured_level, logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
