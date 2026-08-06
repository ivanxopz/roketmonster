"""Lectura limitada de CSV y XLSX sin ejecutar contenido del archivo."""

from __future__ import annotations

import csv
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

from roketmonster.modules.imports.application.ports import TabularData, TabularReader


class TabularFileError(ValueError):
    """El archivo no cumple las reglas de formato o seguridad."""


@dataclass(frozen=True)
class FileLimits:
    max_bytes: int = 10 * 1024 * 1024
    max_rows: int = 10_000
    max_columns: int = 100


class SecureTabularReader(TabularReader):
    def __init__(self, limits: FileLimits | None = None):
        self._limits = limits or FileLimits()

    def read(self, path: Path) -> TabularData:
        path = path.resolve()
        self._validate_file(path)
        if path.suffix.lower() == ".csv":
            return self._read_csv(path)
        return self._read_xlsx(path)

    def _validate_file(self, path: Path) -> None:
        if not path.is_file():
            raise TabularFileError("El archivo no existe o no es accesible.")
        if path.suffix.lower() not in {".csv", ".xlsx"}:
            raise TabularFileError("Formato no permitido; use CSV o XLSX sin macros.")
        size = path.stat().st_size
        if size == 0:
            raise TabularFileError("El archivo está vacío.")
        if size > self._limits.max_bytes:
            raise TabularFileError("El archivo supera el límite permitido de 10 MB.")

    def _read_csv(self, path: Path) -> TabularData:
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as stream:
                sample = stream.read(8192)
                stream.seek(0)
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
                except csv.Error:
                    dialect = csv.excel
                reader = csv.DictReader(stream, dialect=dialect)
                headers = self._validate_headers(reader.fieldnames)
                rows: list[dict[str, Any]] = []
                for row_number, row in enumerate(reader, start=2):
                    if row_number > self._limits.max_rows + 1:
                        raise TabularFileError("El archivo supera las 10.000 filas permitidas.")
                    if None in row:
                        raise TabularFileError(
                            f"La fila {row_number} contiene columnas adicionales."
                        )
                    cleaned = {header: self._clean_csv_value(row.get(header)) for header in headers}
                    if any(value not in {None, ""} for value in cleaned.values()):
                        rows.append(cleaned)
        except UnicodeDecodeError as error:
            raise TabularFileError("El CSV debe utilizar codificación UTF-8.") from error
        return self._finish(headers, rows)

    def _read_xlsx(self, path: Path) -> TabularData:
        try:
            workbook = load_workbook(
                path,
                read_only=True,
                data_only=False,
                keep_links=False,
            )
        except Exception as error:
            raise TabularFileError("El archivo XLSX está dañado o no es válido.") from error

        try:
            sheet = workbook.active
            if sheet is None:
                raise TabularFileError("El archivo XLSX no contiene una hoja activa.")
            iterator = sheet.iter_rows()
            header_cells = next(iterator, None)
            headers = self._validate_headers(
                [cell.value if cell.value is not None else "" for cell in header_cells or ()]
            )
            rows: list[dict[str, Any]] = []
            for row_number, cells in enumerate(iterator, start=2):
                if row_number > self._limits.max_rows + 1:
                    raise TabularFileError("El archivo supera las 10.000 filas permitidas.")
                if len(cells) > self._limits.max_columns:
                    raise TabularFileError("El archivo supera las 100 columnas permitidas.")
                values: list[Any] = []
                for cell in cells[: len(headers)]:
                    if cell.data_type == "f":
                        raise TabularFileError(
                            f"La fila {row_number} contiene fórmulas; conviértalas a valores."
                        )
                    values.append(cell.value)
                values.extend([None] * (len(headers) - len(values)))
                row = dict(zip(headers, values, strict=True))
                if any(value not in {None, ""} for value in row.values()):
                    rows.append(row)
        finally:
            workbook.close()
        return self._finish(headers, rows)

    def _validate_headers(self, raw_headers: Sequence[Any] | None) -> tuple[str, ...]:
        if not raw_headers:
            raise TabularFileError("No se encontraron encabezados.")
        headers = tuple(str(header).strip() for header in raw_headers)
        if len(headers) > self._limits.max_columns:
            raise TabularFileError("El archivo supera las 100 columnas permitidas.")
        if any(not header for header in headers):
            raise TabularFileError("Todos los encabezados deben tener nombre.")
        normalized = [header.casefold() for header in headers]
        if len(set(normalized)) != len(normalized):
            raise TabularFileError("Los encabezados no pueden estar duplicados.")
        return headers

    @staticmethod
    def _clean_csv_value(value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if cleaned.startswith("="):
            raise TabularFileError("El CSV contiene una fórmula no permitida.")
        return cleaned

    @staticmethod
    def _finish(headers: tuple[str, ...], rows: list[dict[str, Any]]) -> TabularData:
        if not rows:
            raise TabularFileError("El archivo no contiene filas de datos.")
        return TabularData(headers=headers, rows=tuple(rows))
