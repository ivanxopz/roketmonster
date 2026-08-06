import tempfile
import unittest
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


class MigrationTests(unittest.TestCase):
    def test_upgrade_and_downgrade_initial_schema(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            database_path = Path(temporary_directory) / "migration.db"
            config = Config("alembic.ini")
            config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")

            command.upgrade(config, "head")
            engine = create_engine(f"sqlite:///{database_path.as_posix()}")
            tables = set(inspect(engine).get_table_names())
            engine.dispose()

            self.assertTrue(
                {
                    "sales_sources",
                    "customers",
                    "orders",
                    "order_items",
                    "order_documents",
                    "order_events",
                    "print_jobs",
                    "email_ingestions",
                    "channel_sync_runs",
                }.issubset(tables)
            )

            command.downgrade(config, "base")
            engine = create_engine(f"sqlite:///{database_path.as_posix()}")
            remaining_tables = set(inspect(engine).get_table_names())
            engine.dispose()

            self.assertEqual(remaining_tables, {"alembic_version"})


if __name__ == "__main__":
    unittest.main()
