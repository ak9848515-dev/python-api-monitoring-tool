import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from api_monitor.retention import (
    delete_expired_reports,
    find_expired_reports,
)


class RetentionTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.output_dir = Path(self.temp_dir.name)
        self.now = datetime(2026, 11, 27, 15, 0, 0, tzinfo=timezone.utc)

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_file(self, name):
        path = self.output_dir / name
        path.write_text("test report", encoding="utf-8")
        return path

    def test_finds_expired_timestamped_reports(self):
        old_csv = self.create_file("api_report_20261001_120000.csv")
        old_html = self.create_file("api_report_20261001_120000.html")
        recent = self.create_file("api_report_20261127_140000.csv")

        expired = find_expired_reports(self.output_dir, 30, self.now)

        self.assertEqual(set(expired), {old_csv, old_html})
        self.assertTrue(recent.exists())

    def test_preview_does_not_delete_files(self):
        old_report = self.create_file("api_report_20261001_120000.csv")

        find_expired_reports(self.output_dir, 30, self.now)

        self.assertTrue(old_report.exists())

    def test_protected_and_malformed_files_are_ignored(self):
        dashboard = self.create_file("dashboard.html")
        database = self.create_file("history.sqlite3")
        malformed = self.create_file("api_report_bad.csv")
        log = self.create_file("monitor.log")

        expired = find_expired_reports(self.output_dir, 30, self.now)

        self.assertEqual(expired, [])
        for path in (dashboard, database, malformed, log):
            self.assertTrue(path.exists())

    def test_invalid_retention_days_are_rejected(self):
        for value in (0, -1, True):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    find_expired_reports(self.output_dir, value, self.now)

    def test_delete_removes_only_expired_timestamped_reports(self):
        old_report = self.create_file("api_report_20261001_120000.csv")
        recent_report = self.create_file("api_report_20261127_140000.csv")
        dashboard = self.create_file("dashboard.html")
        database = self.create_file("history.sqlite3")

        deleted = delete_expired_reports(self.output_dir, 30, self.now)

        self.assertEqual(deleted, [old_report])
        self.assertFalse(old_report.exists())
        self.assertTrue(recent_report.exists())
        self.assertTrue(dashboard.exists())
        self.assertTrue(database.exists())


if __name__ == "__main__":
    unittest.main()
