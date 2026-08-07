import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook, load_workbook

from roketmonster.infrastructure.database import create_database_engine, create_session_factory
from roketmonster.modules.imports.application.services import (
    ImportConfirmationRequired,
    InvalidImport,
    ManualOrderService,
    OrderImportService,
)
from roketmonster.modules.imports.domain.models import ImportField
from roketmonster.modules.imports.infrastructure.tabular_reader import (
    SecureTabularReader,
    TabularFileError,
)
from roketmonster.modules.imports.infrastructure.xlsx_template_writer import (
    XlsxOrderTemplateWriter,
)
from roketmonster.modules.orders.infrastructure.orm import Base
from roketmonster.modules.orders.infrastructure.sqlite_repository import SqliteOrderRepository

MAPPING = {
    ImportField.ORDER_ID: "N° Pedido",
    ImportField.PLACED_AT: "Fecha",
    ImportField.CUSTOMER_NAME: "Cliente",
    ImportField.CUSTOMER_EMAIL: "Correo",
    ImportField.PRODUCT_NAME: "Producto",
    ImportField.SKU: "SKU",
    ImportField.QUANTITY: "Cantidad",
    ImportField.UNIT_PRICE: "Precio unitario",
    ImportField.STATUS: "Estado",
}


class OrderImportTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.engine = create_database_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        repository = SqliteOrderRepository(create_session_factory(self.engine))
        self.repository = repository
        self.service = OrderImportService(SecureTabularReader(), repository)

    def tearDown(self):
        self.engine.dispose()
        self.temporary_directory.cleanup()

    def _write_csv(self, rows: list[str]) -> Path:
        path = self.root / "pedidos.csv"
        content = "\n".join(
            [
                "N° Pedido;Fecha;Cliente;Correo;Producto;SKU;Cantidad;Precio unitario;Estado",
                *rows,
            ]
        )
        path.write_text(content, encoding="utf-8")
        return path

    def test_preview_suggests_mapping_and_groups_order_items(self):
        path = self._write_csv(
            [
                "100;06/08/2026;Ana;ana@example.com;Agenda;A-1;2;$10.000;confirmado",
                "100;06/08/2026;Ana;ana@example.com;Sticker;S-1;3;$1.500;confirmado",
            ]
        )

        preview = self.service.preview(path)
        validation = self.service.validate(path, mapping=MAPPING)

        self.assertEqual(preview.row_count, 2)
        self.assertEqual(preview.suggested_mapping[ImportField.ORDER_ID], "N° Pedido")
        self.assertTrue(validation.is_valid)
        self.assertEqual(len(validation.orders), 1)
        self.assertEqual(len(validation.orders[0].items), 2)
        self.assertEqual(validation.orders[0].grand_total, 24500)

    def test_commit_requires_confirmation_and_is_idempotent(self):
        path = self._write_csv(["101;2026-08-06;Luis;luis@example.com;Taza;T-1;1;6500;pendiente"])
        validation = self.service.validate(path, mapping=MAPPING)

        with self.assertRaises(ImportConfirmationRequired):
            self.service.commit(validation)

        first_ids = self.service.commit(validation, confirmed=True)
        repeated_validation = self.service.validate(path, mapping=MAPPING)
        second_ids = self.service.commit(validation, confirmed=True)

        self.assertEqual(first_ids, second_ids)
        self.assertEqual(repeated_validation.existing_order_ids, ["101"])
        self.assertEqual(len(self.repository.list()), 1)

    def test_invalid_row_blocks_entire_import(self):
        path = self._write_csv(
            [
                "102;2026-08-06;Eva;eva@example.com;Cuaderno;C-1;1;5000;confirmado",
                "103;fecha-mala;Eva;eva@example.com;Lápiz;L-1;0;1000;confirmado",
            ]
        )
        validation = self.service.validate(path, mapping=MAPPING)

        self.assertFalse(validation.is_valid)
        self.assertEqual(validation.issues[0].row_number, 3)
        with self.assertRaises(InvalidImport):
            self.service.commit(validation, confirmed=True)
        self.assertEqual(self.repository.list(), [])

    def test_xlsx_formulas_are_rejected(self):
        path = self.root / "formulas.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Pedido", "Total"])
        sheet.append(["100", "=1+1"])
        workbook.save(path)
        workbook.close()

        with self.assertRaisesRegex(TabularFileError, "fórmulas"):
            SecureTabularReader().read(path)

    def test_valid_xlsx_is_imported(self):
        path = self.root / "pedidos.xlsx"
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(list(MAPPING.values()))
        sheet.append(
            ["104", "2026-08-06", "Paz", "paz@example.com", "Postal", "P-1", 2, 2000, "listo"]
        )
        workbook.save(path)
        workbook.close()

        validation = self.service.validate(path, mapping=MAPPING)
        self.service.commit(validation, confirmed=True)

        self.assertTrue(validation.is_valid)
        self.assertEqual(self.repository.list()[0].source_order_id, "104")

    def test_official_template_contains_all_columns_and_instructions(self):
        path = XlsxOrderTemplateWriter().write(self.root / "plantilla")
        workbook = load_workbook(path, read_only=True)

        try:
            self.assertEqual(workbook.sheetnames, ["Pedidos", "Instrucciones"])
            headers = tuple(cell.value for cell in next(workbook["Pedidos"].iter_rows()))
            mapping = self.service.suggest_mapping(headers)
            self.assertEqual(len(headers), 14)
            self.assertEqual(len(mapping), 14)
            self.assertEqual(len(set(mapping.values())), 14)
        finally:
            workbook.close()

    def test_suggested_mapping_never_reuses_a_column(self):
        mapping = self.service.suggest_mapping(("Pedido", "Fecha", "Tienda", "Estado"))

        self.assertEqual(len(mapping.values()), len(set(mapping.values())))

    def test_manual_order_uses_confirmation_and_same_repository(self):
        path = self._write_csv(["105;2026-08-06;Sol;sol@example.com;Tarjeta;T-2;1;3000;confirmado"])
        order = self.service.validate(path, mapping=MAPPING).orders[0]
        manual_service = ManualOrderService(self.repository)

        with self.assertRaises(ImportConfirmationRequired):
            manual_service.register(order)
        order_id = manual_service.register(order, confirmed=True)

        self.assertGreater(order_id, 0)
        self.assertEqual(len(self.repository.list()), 1)

    def test_macro_enabled_format_is_rejected(self):
        path = self.root / "pedidos.xlsm"
        path.write_bytes(b"not-a-workbook")

        with self.assertRaisesRegex(TabularFileError, "Formato no permitido"):
            SecureTabularReader().read(path)


if __name__ == "__main__":
    unittest.main()
