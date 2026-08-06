"""Rutas separadas para recursos empaquetados y datos persistentes."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def resource_root() -> Path:
    """Ubica archivos de solo lectura tanto en fuente como en PyInstaller."""
    if getattr(sys, "frozen", False):
        bundle_root = getattr(sys, "_MEIPASS", None)
        if not bundle_root:
            raise RuntimeError("El paquete no informa su directorio de recursos.")
        return Path(bundle_root).resolve()
    return Path(__file__).resolve().parents[3]


def application_data_root() -> Path:
    """Entrega una ubicación estable y escribible para datos del operador."""
    override = os.environ.get("ROKETMONSTER_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        if not local_app_data:
            local_app_data = str(Path.home() / "AppData" / "Local")
        return (Path(local_app_data) / "ROKETMONSTER").resolve()
    return resource_root()


RESOURCE_ROOT = resource_root()
APPLICATION_DATA_ROOT = application_data_root()
