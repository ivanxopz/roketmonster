import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QDesktopServices  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QComboBox,
    QFileDialog,
    QHeaderView,
    QMessageBox,
)

from roketmonster.bootstrap import build_services  # noqa: E402
from roketmonster.config import AppSettings  # noqa: E402
from roketmonster.modules.orders.application.services import OrderArchivingService  # noqa: E402
from roketmonster.modules.orders.domain.models import OrderStatus  # noqa: E402
from roketmonster.modules.orders.infrastructure.xlsx_archive_writer import (  # noqa: E402
    XlsxOrderArchiveWriter,
)
from roketmonster.presentation.desktop.app import create_application  # noqa: E402
from roketmonster.presentation.desktop.main_window import MainWindow  # noqa: E402
from roketmonster.presentation.desktop.order_detail import OrderDetailDialog  # noqa: E402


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

    def test_window_has_three_primary_sections_and_ten_embedded_routes(self):
        self.assertEqual(self.window.stack.count(), 3)
        self.assertEqual(self.window.navigation.buttons().__len__(), 3)
        self.assertEqual(self.window.sync_hub_page.workspace_stack.count(), 11)
        self.assertEqual(self.window.stack.indexOf(self.window.import_page), -1)
        self.assertGreater(
            self.window.sync_hub_page.workspace_stack.indexOf(self.window.import_page),
            0,
        )
        self.assertEqual(self.window.windowTitle(), "ROKETMONSTER · Seguimiento de pedidos")
        self.assertEqual(self.window.orders_page.table.rowCount(), 0)
        self.assertEqual(self.window.orders_page.table.columnCount(), 8)
        self.assertFalse(self.window.orders_page.table.isHidden())
        self.assertFalse(self.window.orders_page.empty_label.isHidden())
        orders_header = self.window.orders_page.table.horizontalHeader()
        self.assertEqual(orders_header.sectionResizeMode(0), QHeaderView.ResizeMode.Interactive)
        self.assertEqual(orders_header.sectionResizeMode(2), QHeaderView.ResizeMode.Stretch)
        self.assertEqual(orders_header.sectionResizeMode(3), QHeaderView.ResizeMode.Stretch)
        self.assertFalse(self.window.orders_page.table.wordWrap())
        self.assertTrue(self.window.orders_page.table.updatesEnabled())
        self.assertEqual(self.window.stack.currentWidget(), self.window.sync_hub_page)
        self.assertEqual(self.window.sync_hub_page.route_combo.count(), 10)

    def test_onboarding_route_opens_existing_module(self):
        page = self.window.sync_hub_page
        page.route_combo.setCurrentIndex(page.route_combo.findData("excel"))
        page.open_selected_route()

        self.assertEqual(self.window.stack.currentWidget(), self.window.sync_hub_page)
        self.assertEqual(
            self.window.sync_hub_page.workspace_stack.currentWidget(),
            self.window.import_page,
        )
        self.assertFalse(self.window.sync_hub_page.route_header.isHidden())

    def test_csv_flow_previews_validates_and_saves(self):
        path = Path(self.temporary_directory.name) / "pedidos.csv"
        path.write_text(
            "Pedido;Fecha;Cliente;Producto;Cantidad;Precio\nUI-100;06/08/2026;Ana;Agenda;2;5000\n",
            encoding="utf-8",
        )

        self.window.load_tabular_file(path)
        self.assertEqual(self.window.stack.currentWidget(), self.window.sync_hub_page)
        self.assertEqual(
            self.window.sync_hub_page.workspace_stack.currentWidget(),
            self.window.import_page,
        )

        self.assertEqual(self.window.import_page.preview_table.rowCount(), 1)
        self.assertTrue(self.window.import_page.import_button.isEnabled())
        self.assertFalse(self.window.import_page.mapping_panel.isVisible())
        imported: list[bool] = []
        self.window.import_page.imported.connect(lambda: imported.append(True))
        with patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            self.window.import_page.commit_import()

        deadline = time.monotonic() + 10
        while self.window.import_page.has_active_operations and time.monotonic() < deadline:
            QApplication.processEvents()
        self.assertFalse(self.window.import_page.has_active_operations)
        self.assertEqual(imported, [True])
        self.assertEqual(self.window.orders_page.table.rowCount(), 1)
        self.assertEqual(self.window.orders_page.table.item(0, 0).text(), "UI-100")
        self.assertEqual(self.window.orders_page.table.item(0, 3).text(), "Agenda ×2")

    def test_template_download_creates_official_workbook(self):
        path = Path(self.temporary_directory.name) / "mi-plantilla.xlsx"
        with (
            patch.object(
                QFileDialog,
                "getSaveFileName",
                return_value=(str(path), "Excel (*.xlsx)"),
            ),
            patch.object(QMessageBox, "information") as information,
        ):
            self.window.import_page._download_template()

        self.assertTrue(path.is_file())
        information.assert_called_once()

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

    def test_filters_metrics_and_detail_status_history(self):
        page = self.window.manual_page
        page.order_id.setText("TRACK-1")
        page.customer_name.setText("Camila")
        page.product_name.setText("Agenda")
        page.unit_price.setValue(5000)
        with patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            page.save_order()

        orders_page = self.window.orders_page
        self.assertEqual(orders_page._metric_labels[None].text(), "1")
        orders_page.search_input.setText("no-existe")
        orders_page.refresh()
        self.assertEqual(orders_page.table.rowCount(), 0)
        orders_page.clear_filters()
        orders_page.table.selectRow(0)
        reference = orders_page.selected_reference()
        self.assertIsNotNone(reference)

        dialog = OrderDetailDialog(self.services.order_management, reference)
        dialog.status_combo.setCurrentIndex(dialog.status_combo.findData(OrderStatus.PREPARING))
        with (
            patch.object(
                QMessageBox,
                "question",
                return_value=QMessageBox.StandardButton.Yes,
            ),
            patch.object(QMessageBox, "critical") as critical,
        ):
            dialog.change_status()

        critical.assert_not_called()
        self.assertEqual(dialog.history_table.rowCount(), 2)
        self.assertEqual(
            self.services.order_management.get(reference).status,
            OrderStatus.PREPARING,
        )
        dialog.close()

    def test_order_status_can_be_changed_quickly_from_table(self):
        page = self.window.manual_page
        page.order_id.setText("QUICK-STATUS-1")
        page.customer_name.setText("Martina")
        page.product_name.setText("Set de etiquetas")
        page.unit_price.setValue(4500)
        with patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            page.save_order()

        orders_page = self.window.orders_page
        reference = orders_page.selected_reference()
        if reference is None:
            orders_page.table.selectRow(0)
            reference = orders_page.selected_reference()
        self.assertIsNotNone(reference)
        selector = orders_page.table.cellWidget(0, 4)
        self.assertIsInstance(selector, QComboBox)
        self.assertEqual(selector.currentData(), OrderStatus.PENDING_REVIEW)

        with (
            patch.object(
                QMessageBox,
                "question",
                return_value=QMessageBox.StandardButton.No,
            ),
            patch.object(QMessageBox, "critical") as critical,
        ):
            selector.setCurrentIndex(selector.findData(OrderStatus.READY))

        critical.assert_not_called()
        self.assertEqual(
            self.services.order_management.get(reference).status,
            OrderStatus.PENDING_REVIEW,
        )
        self.assertEqual(selector.currentData(), OrderStatus.PENDING_REVIEW)

        with (
            patch.object(
                QMessageBox,
                "question",
                return_value=QMessageBox.StandardButton.Yes,
            ),
            patch.object(QMessageBox, "critical") as critical,
        ):
            selector.setCurrentIndex(selector.findData(OrderStatus.PREPARING))

        critical.assert_not_called()
        self.assertEqual(
            self.services.order_management.get(reference).status,
            OrderStatus.PREPARING,
        )
        self.assertEqual(len(self.services.order_management.history(reference)), 2)
        self.assertEqual(orders_page._metric_labels[OrderStatus.PREPARING].text(), "1")

    def test_filtered_orders_are_exported_and_removed_from_view(self):
        page = self.window.manual_page
        page.order_id.setText("ARCHIVE-READY-1")
        page.customer_name.setText("Josefina")
        page.product_name.setText("Agenda")
        page.quantity.setValue(2)
        page.unit_price.setValue(5000)
        with patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            page.save_order()

        orders_page = self.window.orders_page
        orders_page.table.selectRow(0)
        reference = orders_page.selected_reference()
        self.assertIsNotNone(reference)
        self.services.order_management.change_status(
            reference,
            OrderStatus.READY,
            confirmed=True,
        )
        orders_page._archive_service = OrderArchivingService(
            self.services.orders,
            XlsxOrderArchiveWriter(),
            Path(self.temporary_directory.name) / "archives",
        )
        orders_page.status_filter.setCurrentIndex(
            orders_page.status_filter.findData(OrderStatus.READY)
        )
        self.assertEqual(orders_page.table.rowCount(), 1)
        self.assertTrue(orders_page.archive_button.isEnabled())
        self.assertEqual(orders_page.archive_button.text(), "Sacar 1 de la vista")

        with (
            patch.object(
                QMessageBox,
                "question",
                return_value=QMessageBox.StandardButton.Yes,
            ),
            patch.object(QMessageBox, "information") as information,
            patch.object(QMessageBox, "critical") as critical,
            patch.object(QDesktopServices, "openUrl", return_value=True) as open_url,
        ):
            orders_page.archive_visible_orders()

        critical.assert_not_called()
        information.assert_called_once()
        open_url.assert_called_once()
        self.assertEqual(orders_page.table.rowCount(), 0)
        self.assertEqual(orders_page._metric_labels[None].text(), "0")
        self.assertFalse(orders_page.archive_result_card.isHidden())
        self.assertIn("Excel creado:", orders_page.archive_result_label.text())
        archive_files = list(
            (Path(self.temporary_directory.name) / "archives").rglob("*.xlsx")
        )
        self.assertEqual(len(archive_files), 1)

    def test_orders_page_opens_persistent_archive_directory(self):
        archive_directory = Path(self.temporary_directory.name) / "archives"
        orders_page = self.window.orders_page
        orders_page._archive_service = OrderArchivingService(
            self.services.orders,
            XlsxOrderArchiveWriter(),
            archive_directory,
        )

        with (
            patch.object(QDesktopServices, "openUrl", return_value=True) as open_url,
            patch.object(QMessageBox, "critical") as critical,
            patch.object(QMessageBox, "warning") as warning,
        ):
            orders_page.open_archive_folder()

        self.assertTrue(archive_directory.is_dir())
        open_url.assert_called_once()
        self.assertEqual(
            Path(open_url.call_args.args[0].toLocalFile()).resolve(),
            archive_directory.resolve(),
        )
        critical.assert_not_called()
        warning.assert_not_called()

    def test_printing_page_generates_mandatory_preview(self):
        page = self.window.manual_page
        page.order_id.setText("PRINT-UI-1")
        page.customer_name.setText("Elena")
        page.product_name.setText("Etiqueta")
        page.unit_price.setValue(2500)
        with patch.object(
            QMessageBox,
            "question",
            return_value=QMessageBox.StandardButton.Yes,
        ):
            page.save_order()

        printing_page = self.window.printing_page
        printing_page.refresh()
        self.assertEqual(printing_page.printer_combo.count(), 0)
        self.assertFalse(printing_page.printer_combo.isEnabled())
        with patch.object(
            self.services.printing,
            "available_printers",
            return_value=["Impresora local de prueba"],
        ):
            printing_page.refresh_printers()
        self.assertEqual(printing_page.printer_combo.currentText(), "Impresora local de prueba")
        printing_page.generate_preview()

        self.assertIsNotNone(printing_page._preview)
        self.assertTrue(printing_page.export_button.isEnabled())
        self.assertEqual(printing_page._pdf_document.pageCount(), 1)
        self.assertEqual(printing_page.history_table.rowCount(), 1)


if __name__ == "__main__":
    unittest.main()
