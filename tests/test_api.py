
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from api_monitor.api import app
from api_monitor.checker import TestResult

from api_monitor import api as api_module

api_output_dir = api_module.OUTPUT_DIR

client = TestClient(app)


class ApiTests(unittest.TestCase):

    def test_health_endpoint(self):
        response = client.get("/health")

        self.assertEqual(response.status_code, 200)

        self.assertEqual(
            response.json(),
            {
                "status": "healthy",
                "service": "API Monitoring Service",
            },
        )

    def test_monitor_run_endpoint(self):

        sample_case = {
            "name": "Test API",
            "url": "https://example.com",
            "expected_status": 200,
        }

        sample_result = TestResult(
            name="Test API",
            url="https://example.com",
            expected_status=200,
            actual_status=200,
            result="PASS",
            performance_status="NORMAL",
            response_time_seconds=0.25,
            checked_at_utc="2026-12-13T10:00:00+00:00",
            error="",
        )

        with patch("api_monitor.api.load_cases") as mock_load, \
             patch("api_monitor.api.run_check") as mock_check, \
             patch("api_monitor.api.write_reports") as mock_reports, \
             patch("api_monitor.api.record_run") as mock_record, \
             patch("api_monitor.api.build_dashboard") as mock_dashboard:

            mock_load.return_value = [sample_case]
            mock_check.return_value = sample_result

            mock_reports.return_value = (
                Path("reports/test.csv"),
                Path("reports/test.html"),
            )

            mock_record.return_value = 123

            response = client.post("/monitor/run")

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(data["status"], "completed")
        self.assertEqual(data["run_id"], 123)

        self.assertEqual(data["summary"]["total"], 1)
        self.assertEqual(data["summary"]["passed"], 1)
        self.assertEqual(data["summary"]["failed"], 0)
        self.assertEqual(data["summary"]["errors"], 0)

        self.assertEqual(len(data["results"]), 1)
        self.assertEqual(data["results"][0]["result"], "PASS")

        mock_load.assert_called_once()
        mock_check.assert_called_once()
        mock_reports.assert_called_once()
        mock_record.assert_called_once()
        mock_dashboard.assert_called_once()

    def test_monitor_history_default_limit(self):
        sample_checks = [
            {
                "id": 1,
                "run_id": 101,
                "name": "Test API",
                "result": "PASS",
            }
        ]

        with patch("api_monitor.api.fetch_monitoring_history") as mock_history:
            mock_history.return_value = sample_checks

            response = client.get("/monitor/history")

        self.assertEqual(response.status_code, 200)

        data = response.json()

        self.assertEqual(data["status"], "success")
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["checks"], sample_checks)

        mock_history.assert_called_once_with(
            api_output_dir / "history.sqlite3",
            result_filter=None,
            limit=50,
        )

    def test_monitor_history_custom_limit(self):
        with patch("api_monitor.api.fetch_monitoring_history") as mock_history:
            mock_history.return_value = []

            response = client.get("/monitor/history?limit=20")

        self.assertEqual(response.status_code, 200)

        mock_history.assert_called_once_with(
            api_output_dir / "history.sqlite3",
            result_filter=None,
            limit=20,
        )


    def test_monitor_history_empty_database(self):
        with patch("api_monitor.api.fetch_monitoring_history") as mock_history:
            mock_history.return_value = []

            response = client.get("/monitor/history")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "success")
        self.assertEqual(response.json()["count"], 0)
        self.assertEqual(response.json()["checks"], [])

        mock_history.assert_called_once_with(
            api_output_dir / "history.sqlite3",
            result_filter=None,
            limit=50,
        )


    def test_monitor_history_rejects_invalid_limit(self):
        with patch("api_monitor.api.fetch_monitoring_history") as mock_history:
            response = client.get("/monitor/history?limit=201")

        self.assertEqual(response.status_code, 422)
        mock_history.assert_not_called()


    def test_monitor_history_filters_failed_checks(self):
        sample_checks = [
            {"id": 1, "result": "FAIL"},
            {"id": 2, "result": "ERROR"},
        ]
        with patch("api_monitor.api.fetch_monitoring_history") as mock_history:
            mock_history.return_value = sample_checks
            response = client.get(
                "/monitor/history?result=FAIL,ERROR&limit=20"
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 2)
        self.assertEqual(response.json()["checks"], sample_checks)

        mock_history.assert_called_once_with(
            api_output_dir / "history.sqlite3",
            result_filter=["FAIL", "ERROR"],
            limit=20,
        )

    def test_monitor_history_rejects_invalid_filter(self):
        with patch("api_monitor.api.fetch_monitoring_history") as mock_history:
            mock_history.side_effect = ValueError(
                "result_filter must contain PASS, FAIL, or ERROR"
            )

            response = client.get("/monitor/history?result=UNKNOWN")

        self.assertEqual(response.status_code, 422)

        mock_history.assert_called_once_with(
            api_output_dir / "history.sqlite3",
            result_filter=["UNKNOWN"],
            limit=50,
        )
if __name__ == "__main__":
    unittest.main()
