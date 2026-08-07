import tempfile
import unittest
from pathlib import Path

from roketmonster.presentation.desktop.file_drop import (
    InvalidTabularDrop,
    tabular_drop_candidate,
)


class FileDropTests(unittest.TestCase):
    def test_accepts_one_local_csv_or_xlsx(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            xlsx = root / "pedidos.XLSX"
            xlsx.touch()

            self.assertEqual(tabular_drop_candidate([xlsx]), xlsx.resolve())

    def test_rejects_multiple_files_directories_and_other_formats(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv = root / "pedidos.csv"
            pdf = root / "pedidos.pdf"
            csv.touch()
            pdf.touch()

            with self.assertRaisesRegex(InvalidTabularDrop, "un solo archivo"):
                tabular_drop_candidate([csv, pdf])
            with self.assertRaisesRegex(InvalidTabularDrop, "no es un archivo"):
                tabular_drop_candidate([root])
            with self.assertRaisesRegex(InvalidTabularDrop, "Formato no permitido"):
                tabular_drop_candidate([pdf])


if __name__ == "__main__":
    unittest.main()
