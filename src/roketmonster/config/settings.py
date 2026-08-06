"""Configuración centralizada y segura de la aplicación."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

from roketmonster.config.paths import APPLICATION_DATA_ROOT, RESOURCE_ROOT

PROJECT_ROOT = RESOURCE_ROOT
load_dotenv(APPLICATION_DATA_ROOT / ".env", override=False)


class ConfigurationError(RuntimeError):
    """Indica que la configuración no es válida o está incompleta."""


def _value(source: Mapping[str, str], name: str, default: str) -> str:
    value = source.get(name, default).strip()
    if not value:
        raise ConfigurationError(f"La variable {name} no puede estar vacía.")
    return value


@dataclass(frozen=True)
class AppSettings:
    environment: str = "development"
    database_url: str = "sqlite:///./data/roketmonster.db"
    log_level: str = "INFO"

    @classmethod
    def from_mapping(cls, source: Mapping[str, str]) -> AppSettings:
        environment = _value(
            source, "ROKETMONSTER_ENVIRONMENT", "development"
        ).lower()
        if environment not in {"development", "test", "production"}:
            raise ConfigurationError(
                "ROKETMONSTER_ENVIRONMENT debe ser development, test o production."
            )

        log_level = _value(source, "ROKETMONSTER_LOG_LEVEL", "INFO").upper()
        if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ConfigurationError("ROKETMONSTER_LOG_LEVEL no es válido.")

        return cls(
            environment=environment,
            database_url=_value(
                source,
                "ROKETMONSTER_DATABASE_URL",
                "sqlite:///./data/roketmonster.db",
            ),
            log_level=log_level,
        )


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    return AppSettings.from_mapping(os.environ)


def clear_settings_cache() -> None:
    get_settings.cache_clear()
