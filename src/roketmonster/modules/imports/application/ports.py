"""Puertos para leer fuentes tabulares sin acoplar la aplicación a librerías."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TabularData:
    headers: tuple[str, ...]
    rows: tuple[dict[str, Any], ...]


class TabularReader(ABC):
    @abstractmethod
    def read(self, path: Path) -> TabularData:
        """Lee un archivo validado y devuelve encabezados con filas."""


class OrderTemplateWriter(ABC):
    @abstractmethod
    def write(self, path: Path) -> Path:
        """Crea la plantilla oficial de importación y devuelve su ruta."""
