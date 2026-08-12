"""Punto de entrada ejecutable de ROKETMONSTER."""

from __future__ import annotations

import json
import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from roketmonster.bootstrap import build_services
from roketmonster.config.paths import APPLICATION_DATA_ROOT
from roketmonster.modules.email_ingestion.infrastructure.credential_store import (
    KeyringCredentialStore,
)
from roketmonster.presentation.desktop.main_window import MainWindow
from roketmonster.presentation.desktop.style import APP_STYLE


def create_application(arguments: list[str] | None = None) -> QApplication:
    existing = QApplication.instance()
    application = (
        existing if isinstance(existing, QApplication) else QApplication(arguments or sys.argv)
    )
    application.setApplicationName("ROKETMONSTER")
    application.setOrganizationName("Ivan Höger")
    application.setStyleSheet(APP_STYLE)
    return application


def _write_smoke_result(*, passed: bool, detail: str) -> None:
    APPLICATION_DATA_ROOT.mkdir(parents=True, exist_ok=True)
    result_path = APPLICATION_DATA_ROOT / "smoke-result.json"
    result_path.write_text(
        json.dumps(
            {"passed": passed, "detail": detail[:500]},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def main() -> int:
    smoke_test = "--smoke-test" in sys.argv
    if smoke_test:
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    application = create_application()
    try:
        services = build_services()
    except Exception as error:
        if smoke_test:
            _write_smoke_result(passed=False, detail=str(error))
            return 1
        QMessageBox.critical(
            None,
            "No fue posible iniciar ROKETMONSTER",
            f"La base de datos no pudo prepararse.\n\n{error}",
        )
        return 1
    window = MainWindow(services)
    if smoke_test:
        try:
            KeyringCredentialStore().get("package-smoke-read-only")
            window.show()
            application.processEvents()
            valid = (
                window.stack.count() == 3
                and window.sync_hub_page.workspace_stack.count() == 11
                and window.sync_hub_page.route_combo.count() == 10
                and window.orders_page.table.columnCount() == 8
                and not window.orders_page.table.isHidden()
                and window.printing_page.printer_combo.count() == 0
                and window.acceptDrops()
                and window.import_page.template_button.isEnabled()
            )
            window.close()
            _write_smoke_result(
                passed=valid,
                detail=(
                    "Panel, impresión privada, migraciones, credenciales y rutas operativas."
                    if valid
                    else "UI incompleta."
                ),
            )
            return 0 if valid else 2
        except Exception as error:
            window.close()
            _write_smoke_result(passed=False, detail=str(error))
            return 3
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
