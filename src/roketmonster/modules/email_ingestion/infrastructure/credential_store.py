"""Almacén de tokens OAuth respaldado por el gestor seguro del sistema."""

from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import suppress


class CredentialStore(ABC):
    @abstractmethod
    def get(self, key: str) -> str | None:
        """Recupera un secreto sin registrarlo ni exponerlo."""

    @abstractmethod
    def set(self, key: str, value: str) -> None:
        """Almacena un secreto en el backend del sistema."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Elimina un secreto de forma idempotente."""


class KeyringCredentialStore(CredentialStore):
    def __init__(self, service_name: str = "roketmonster") -> None:
        self._service_name = service_name

    def get(self, key: str) -> str | None:
        import keyring

        return keyring.get_password(self._service_name, key)

    def set(self, key: str, value: str) -> None:
        import keyring

        keyring.set_password(self._service_name, key, value)

    def delete(self, key: str) -> None:
        import keyring
        from keyring.errors import PasswordDeleteError

        with suppress(PasswordDeleteError):
            keyring.delete_password(self._service_name, key)
