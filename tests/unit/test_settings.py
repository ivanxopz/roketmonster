import unittest

from roketmonster.config.settings import AppSettings, ConfigurationError


class SettingsTests(unittest.TestCase):
    def test_defaults_are_local_and_safe(self):
        settings = AppSettings.from_mapping({})

        self.assertEqual(settings.environment, "development")
        self.assertTrue(settings.database_url.startswith("sqlite"))

    def test_environment_is_validated(self):
        with self.assertRaises(ConfigurationError):
            AppSettings.from_mapping({"ROKETMONSTER_ENVIRONMENT": "unknown"})

    def test_log_level_is_normalized(self):
        settings = AppSettings.from_mapping({"ROKETMONSTER_LOG_LEVEL": "warning"})

        self.assertEqual(settings.log_level, "WARNING")


if __name__ == "__main__":
    unittest.main()
