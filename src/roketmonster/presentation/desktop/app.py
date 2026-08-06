"""Punto de entrada ejecutable de ROKETMONSTER."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from roketmonster.bootstrap import build_services
from roketmonster.presentation.desktop.main_window import MainWindow
from roketmonster.presentation.desktop.style import APP_STYLE


def create_application(arguments: list[str] | None = None) -> QApplication:
    existing = QApplication.instance()
    application = (
        existing
        if isinstance(existing, QApplication)
        else QApplication(arguments or sys.argv)
    )
    application.setApplicationName("ROKETMONSTER")
    application.setOrganizationName("Ivan Höger")
    application.setStyleSheet(APP_STYLE)
    return application


def main() -> int:
    application = create_application()
    try:
        services = build_services()
    except Exception as error:
        QMessageBox.critical(
            None,
            "No fue posible iniciar ROKETMONSTER",
            f"La base de datos no pudo prepararse.\n\n{error}",
        )
        return 1
    window = MainWindow(services)
    window.show()
    return application.exec()


if __name__ == "__main__":
    raise SystemExit(main())
