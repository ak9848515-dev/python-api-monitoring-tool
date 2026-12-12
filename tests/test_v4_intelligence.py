import tempfile
import unittest
from pathlib import Path
from api_monitor.checker import TestResult
from api_monitor.history import record_run, get_dashboard_data
from api_monitor.dashboard import build_dashboard

class V4IntelligenceTests(unittest.TestCase):
    def result(self, seconds, stamp):
        return TestResult("API","https://example.test",200,200,"PASS",
                          "SLOW" if seconds>3 else "NORMAL",seconds,stamp)
    def test_health_score_and_trend_samples(self):
        with tempfile.TemporaryDirectory() as temp:
            db=Path(temp)/"history.sqlite3"
            record_run([self.result(2.0,"2026-11-25T05:00:00+00:00")],db)
            record_run([self.result(4.0,"2026-11-25T05:01:00+00:00")],db)
            endpoint=get_dashboard_data(db)["endpoints"][0]
            self.assertEqual(len(endpoint["trend"]),2)
            self.assertAlmostEqual(endpoint["average_latency"],3.0)
            self.assertEqual(endpoint["health_score"],100.0)
    def test_dashboard_uses_configured_slow_threshold(self):
        with tempfile.TemporaryDirectory() as temp:
            db = Path(temp) / "history.sqlite3"
            out = Path(temp) / "dashboard.html"

            record_run([
                self.result(2.0, "2026-11-25T05:00:00+00:00")
            ], db)

            default_score = get_dashboard_data(
                db, slow_threshold=3.0
            )["endpoints"][0]["health_score"]

            strict_score = get_dashboard_data(
                db, slow_threshold=1.0
            )["endpoints"][0]["health_score"]

            self.assertNotEqual(default_score, strict_score)

            build_dashboard(db, out, slow_threshold=1.0)
            content = out.read_text(encoding="utf-8")
            self.assertIn("1.000-second threshold", content)

    def test_dashboard_contains_chart_and_health_score(self):
        with tempfile.TemporaryDirectory() as temp:
            db=Path(temp)/"history.sqlite3"; out=Path(temp)/"dashboard.html"
            record_run([self.result(2.0,"2026-11-25T05:00:00+00:00")],db)
            build_dashboard(db,out)
            content=out.read_text(encoding="utf-8")
            self.assertIn("Response-time trends",content)
            self.assertIn("Health score",content)
            self.assertIn("<polyline",content)
if __name__=="__main__": unittest.main()
