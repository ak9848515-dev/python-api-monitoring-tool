
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from api_monitor.api import app
from api_monitor.checker import TestResult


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


if __name__ == "__main__":
    unittest.main()
