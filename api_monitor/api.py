
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query

from api_monitor.checker import (
    load_cases,
    run_check,
    write_reports,
)
from api_monitor.history import (
    record_run,
    get_monitoring_history as fetch_monitoring_history,
)
from api_monitor.dashboard import build_dashboard


app = FastAPI(
    title="Python API Monitoring Service",
    description="REST API for the API monitoring project",
    version="1.0.0",
)

# Resolve paths relative to the project root.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "test_cases.json"
OUTPUT_DIR = PROJECT_ROOT / "reports"


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "API Monitoring Service",
    }


@app.post("/monitor/run")
def run_monitoring():
    try:
        cases = load_cases(CONFIG_PATH)

        results = [
            run_check(case)
            for case in cases
        ]

        csv_path, html_path = write_reports(
            results,
            OUTPUT_DIR,
        )

        database_path = OUTPUT_DIR / "history.sqlite3"
        dashboard_path = OUTPUT_DIR / "dashboard.html"

        run_id = record_run(
            results,
            database_path,
        )

        build_dashboard(
            database_path,
            dashboard_path,
        )

        passed = sum(
            item.result == "PASS"
            for item in results
        )

        failed = sum(
            item.result == "FAIL"
            for item in results
        )

        errors = sum(
            item.result == "ERROR"
            for item in results
        )

        return {
            "status": "completed",
            "run_id": run_id,
            "summary": {
                "total": len(results),
                "passed": passed,
                "failed": failed,
                "errors": errors,
            },
            "results": [
                asdict(item)
                for item in results
            ],
            "reports": {
                "csv": str(csv_path),
                "html": str(html_path),
                "dashboard": str(dashboard_path),
            },
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Monitoring configuration error: {exc}",
        ) from exc

    except OSError as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to write monitoring output.",
        ) from exc



@app.get("/monitor/history")
def get_monitoring_history(
    limit: int = Query(default=50, ge=1, le=200),
    result: str | None = Query(default=None),
):
    database_path = OUTPUT_DIR / "history.sqlite3"

    result_filter = None

    if result is not None:
        result_filter = [
            item.strip().upper()
            for item in result.split(",")
        ]

    try:
        records = fetch_monitoring_history(
            database_path,
            result_filter=result_filter,
            limit=limit,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    return {
        "status": "success",
        "count": len(records),
        "checks": records,
    }
