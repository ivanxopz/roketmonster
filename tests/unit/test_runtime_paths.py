import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from roketmonster.config.paths import application_data_root, resource_root


class RuntimePathTests(unittest.TestCase):
    def test_data_directory_override_is_absolute(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(
            os.environ,
            {"ROKETMONSTER_DATA_DIR": directory},
        ):
            self.assertEqual(application_data_root(), Path(directory).resolve())

    def test_frozen_resources_and_persistent_data_are_separated(self):
        with (
            tempfile.TemporaryDirectory() as bundle,
            tempfile.TemporaryDirectory() as local,
            patch.object(sys, "frozen", True, create=True),
            patch.object(sys, "_MEIPASS", bundle, create=True),
            patch.dict(
                os.environ,
                {"LOCALAPPDATA": local, "ROKETMONSTER_DATA_DIR": ""},
            ),
        ):
            self.assertEqual(resource_root(), Path(bundle).resolve())
            self.assertEqual(
                application_data_root(),
                (Path(local) / "ROKETMONSTER").resolve(),
            )
            self.assertNotEqual(resource_root(), application_data_root())


if __name__ == "__main__":
    unittest.main()
