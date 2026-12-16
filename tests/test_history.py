import tempfile
import unittest
from pathlib import Path

from api_monitor.checker import TestResult
from api_monitor.history import (
    get_dashboard_data,
    get_monitoring_history,
    record_run,
)
from api_monitor.dashboard import build_dashboard


class HistoryTests(unittest.TestCase):
    def make_result(self, name="Example API", url="https://example.com", result="PASS",
                    latency=0.5, performance="NORMAL", checked="2026-11-25T05:00:00+00:00"):
        return TestResult(name, url, 200, 200 if result == "PASS" else (503 if result == "FAIL" else None),
                          result, performance, latency, checked, "" if result != "ERROR" else "Timeout")

    def test_record_run_persists_all_checks(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "reports" / "history.sqlite3"
            run_id = record_run([self.make_result(), self.make_result(name="Second API", url="https://two.test")], db)
            data = get_dashboard_data(db)
            self.assertEqual(run_id, 1)
            self.assertEqual(data["run_count"], 1)
            self.assertEqual(data["check_count"], 2)
            self.assertEqual(data["passed"], 2)

    def test_availability_counts_failures_and_errors_as_unavailable(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "history.sqlite3"
            record_run([
                self.make_result(result="PASS"),
                self.make_result(result="FAIL"),
                self.make_result(result="ERROR"),
            ], db)
            data = get_dashboard_data(db)
            self.assertAlmostEqual(data["availability"], 100 / 3, places=2)
            self.assertEqual(data["failed"], 1)
            self.assertEqual(data["errors"], 1)

    def test_history_accumulates_across_runs(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "history.sqlite3"
            record_run([self.make_result(latency=0.5)], db)
            record_run([self.make_result(latency=1.5, checked="2026-11-25T05:01:00+00:00")], db)
            data = get_dashboard_data(db)
            self.assertEqual(data["run_count"], 2)
            self.assertEqual(data["check_count"], 2)
            self.assertEqual(data["endpoints"][0]["total"], 2)
            self.assertAlmostEqual(data["endpoints"][0]["average_latency"], 1.0)

    def test_overall_latency_is_weighted_by_check_count(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "history.sqlite3"

            record_run([
                self.make_result(latency=0.1),
                self.make_result(latency=0.2),
                self.make_result(latency=0.3),
            ], db)

            record_run([
                self.make_result(
                    latency=1.0,
                    checked="2026-11-25T05:01:00+00:00",
                ),
            ], db)

            data = get_dashboard_data(db)
            self.assertAlmostEqual(data["average_latency"], 0.4)

    def test_empty_history_returns_safe_defaults(self):
        with tempfile.TemporaryDirectory() as temp:
            data = get_dashboard_data(Path(temp) / "missing.sqlite3")
            self.assertEqual(data["run_count"], 0)
            self.assertEqual(data["availability"], 0.0)

    def test_dashboard_is_generated_and_escapes_endpoint_names(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "history.sqlite3"
            output = Path(temp) / "dashboard.html"
            record_run([self.make_result(name="API <one>")], db)
            build_dashboard(db, output)
            content = output.read_text(encoding="utf-8")
            self.assertTrue(output.exists())
            self.assertIn("API &lt;one&gt;", content)
            self.assertIn("Availability", content)
            self.assertIn("Recent monitoring runs", content)

    def test_monitoring_history_filters_failed_checks(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "history.sqlite3"

            record_run([
                self.make_result(result="PASS"),
                self.make_result(result="FAIL"),
                self.make_result(result="ERROR"),
            ], db)

            records = get_monitoring_history(
                db,
                result_filter=["FAIL"],
            )

            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["result"], "FAIL")


    def test_monitoring_history_filters_fail_and_error(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "history.sqlite3"

            record_run([
                self.make_result(result="PASS"),
                self.make_result(result="FAIL"),
                self.make_result(result="ERROR"),
            ], db)

            records = get_monitoring_history(
                db,
                result_filter=["FAIL", "ERROR"],
            )

            self.assertEqual(len(records), 2)
            self.assertEqual(
                {record["result"] for record in records},
                {"FAIL", "ERROR"},
            )


    def test_monitoring_history_returns_all_without_filter(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "history.sqlite3"

            record_run([
                self.make_result(result="PASS"),
                self.make_result(result="FAIL"),
                self.make_result(result="ERROR"),
            ], db)

            records = get_monitoring_history(db)

            self.assertEqual(len(records), 3)
            self.assertEqual(
                {record["result"] for record in records},
                {"PASS", "FAIL", "ERROR"},
            )

    def test_monitoring_history_rejects_invalid_filter(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "history.sqlite3"

            with self.assertRaises(ValueError):
                get_monitoring_history(
                    db,
                    result_filter=["UNKNOWN"],
                )

    def test_monitoring_history_rejects_invalid_limit(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "history.sqlite3"

            with self.assertRaises(ValueError):
                get_monitoring_history(db, limit=500)

if __name__ == "__main__":
    unittest.main()
