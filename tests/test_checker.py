import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from api_monitor.checker import TestResult, load_cases, run_check, write_reports


class CheckerTests(unittest.TestCase):
    def test_load_valid_cases(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cases.json"
            path.write_text('[{"name":"ok","url":"https://example.com","expected_status":200}]', encoding="utf-8")
            self.assertEqual(len(load_cases(path)), 1)

    def test_reject_invalid_url(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cases.json"
            path.write_text('[{"name":"bad","url":"file:///etc/passwd","expected_status":200}]', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_cases(path)

    def test_reject_boolean_http_status(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "cases.json"
            path.write_text('[{"name":"bad","url":"https://example.com","expected_status":true}]', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_cases(path)

    @patch("api_monitor.checker.time.perf_counter", side_effect=[1.0, 1.5])
    @patch("api_monitor.checker.requests.get")
    def test_pass_status(self, mock_get, _clock):
        mock_get.return_value = Mock(status_code=200)
        result = run_check({"name":"ok","url":"https://example.com","expected_status":200})
        self.assertEqual(result.result, "PASS")
        self.assertEqual(result.actual_status, 200)
        self.assertEqual(result.performance_status, "NORMAL")
        self.assertEqual(result.response_time_seconds, 0.5)

    @patch("api_monitor.checker.time.perf_counter", side_effect=[1.0, 5.2])
    @patch("api_monitor.checker.requests.get")
    def test_slow_response_is_warning_not_failure(self, mock_get, _clock):
        mock_get.return_value = Mock(status_code=200)
        result = run_check({"name":"slow","url":"https://example.com","expected_status":200}, slow_threshold=3)
        self.assertEqual(result.result, "PASS")
        self.assertEqual(result.performance_status, "SLOW")

    @patch("api_monitor.checker.requests.get")
    def test_http_status_mismatch(self, mock_get):
        mock_get.return_value = Mock(status_code=503)
        result = run_check({"name":"bad status","url":"https://example.com","expected_status":200})
        self.assertEqual(result.result, "FAIL")

    @patch("api_monitor.checker.requests.get", side_effect=__import__("requests").Timeout("timed out"))
    def test_timeout_is_error(self, _mock_get):
        result = run_check({"name":"timeout","url":"https://example.com","expected_status":200})
        self.assertEqual(result.result, "ERROR")
        self.assertIn("Timeout", result.error)

    def test_reports_created_with_performance_metrics(self):
        result = TestResult("safe <tag>", "https://example.com", 200, 200, "PASS", "SLOW", 3.5, "2026-01-01T00:00:00+00:00")
        with tempfile.TemporaryDirectory() as temp:
            csv_path, html_path = write_reports([result], Path(temp))
            report = html_path.read_text(encoding="utf-8")
            self.assertTrue(csv_path.exists())
            self.assertIn("&lt;tag&gt;", report)
            self.assertIn("Slow responses", report)
            self.assertIn("3.500s", report)
            self.assertIn("SLOW", report)


if __name__ == "__main__":
    unittest.main()
