"""Validación aislada para archivos tabulares arrastrados."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

SUPPORTED_TABULAR_SUFFIXES = {".csv", ".xlsx"}


class InvalidTabularDrop(ValueError):
    """El contenido soltado no representa una importación segura."""


def tabular_drop_candidate(paths: Sequence[Path]) -> Path:
    if len(paths) != 1:
        raise InvalidTabularDrop("Arrastre un solo archivo CSV o XLSX a la vez.")
    path = paths[0].resolve()
    if not path.is_file():
        raise InvalidTabularDrop("El elemento arrastrado no es un archivo accesible.")
    if path.suffix.lower() not in SUPPORTED_TABULAR_SUFFIXES:
        raise InvalidTabularDrop("Formato no permitido; arrastre un archivo CSV o XLSX.")
    return path
