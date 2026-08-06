import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from roketmonster.bootstrap import build_services  # noqa: E402
from roketmonster.config import AppSettings  # noqa: E402
from roketmonster.presentation.desktop.app import create_application  # noqa: E402
from roketmonster.presentation.desktop.main_window import MainWindow  # noqa: E402


class DesktopUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.application = create_application([])

    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "desktop.db"
        settings = AppSettings(database_url=f"sqlite:///{database_path.as_posix()}")
        self.services = build_services(settings)
        self.window = MainWindow(self.services)

    def tearDown(self):
        self.window.close()
        QApplication.processEvents()
        self.temporary_directory.cleanup()

    def test_window_has_three_operational_pages(self):
        self.assertEqual(self.window.stack.count(), 3)
        self.assertEqual(self.window.windowTitle(), "ROKETMONSTER · Seguimiento de pedidos")
        self.assertEqual(self.window.orders_page.table.rowCount(), 0)

    def test_csv_flow_previews_validates_and_saves(self):
        path = Path(self.temporary_directory.name) / "pedidos.csv"
        path.write_text(
            "Pedido;Fecha;Cliente;Producto;Cantidad;Precio\n"
            "UI-100;06/08/2026;Ana;Agenda;2;5000\n",
            encoding="utf-8",
        )

        self.window.import_page.load_file(path)
        self.window.import_page.validate_file()

        self.assertEqual(self.window.import_page.preview_table.rowCount(), 1)
        self.assertTrue(self.window.import_page.import_button.isEnabled())
        with patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            self.window.import_page.commit_import()

        self.assertEqual(self.window.orders_page.table.rowCount(), 1)
        self.assertEqual(self.window.orders_page.table.item(0, 0).text(), "UI-100")

    def test_manual_flow_builds_and_saves_order(self):
        page = self.window.manual_page
        page.order_id.setText("MANUAL-1")
        page.customer_name.setText("Luis")
        page.product_name.setText("Taza")
        page.quantity.setValue(2)
        page.unit_price.setValue(6500)

        with patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            page.save_order()

        self.assertEqual(self.window.orders_page.table.rowCount(), 1)
        self.assertEqual(self.window.orders_page.table.item(0, 0).text(), "MANUAL-1")


if __name__ == "__main__":
    unittest.main()
