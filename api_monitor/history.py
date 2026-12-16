from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from collections.abc import Iterator
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from .checker import TestResult


SCHEMA = """
CREATE TABLE IF NOT EXISTS monitor_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at_utc TEXT NOT NULL,
    total INTEGER NOT NULL,
    passed INTEGER NOT NULL,
    failed INTEGER NOT NULL,
    errors INTEGER NOT NULL,
    slow INTEGER NOT NULL,
    average_latency_seconds REAL
);
CREATE TABLE IF NOT EXISTS monitor_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES monitor_runs(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    expected_status INTEGER NOT NULL,
    actual_status INTEGER,
    result TEXT NOT NULL,
    performance_status TEXT NOT NULL,
    response_time_seconds REAL,
    checked_at_utc TEXT NOT NULL,
    error TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_checks_url ON monitor_checks(url);
CREATE INDEX IF NOT EXISTS idx_checks_run_id ON monitor_checks(run_id);
"""


@contextmanager
def _connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection and always close it after the transaction."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=10.0)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.executescript(SCHEMA)
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def record_run(results: list[Any], db_path: Path) -> int:
    """Persist one completed monitoring run and all endpoint checks."""
    if not results:
        raise ValueError("Cannot store an empty monitoring run.")
    passed = sum(item.result == "PASS" for item in results)
    failed = sum(item.result == "FAIL" for item in results)
    errors = sum(item.result == "ERROR" for item in results)
    slow = sum(item.performance_status == "SLOW" for item in results)
    latencies = [item.response_time_seconds for item in results if item.response_time_seconds is not None]
    average = sum(latencies) / len(latencies) if latencies else None
    started = min(item.checked_at_utc for item in results) or datetime.now(timezone.utc).isoformat()

    with _connect(db_path) as connection:
        cursor = connection.execute(
            """INSERT INTO monitor_runs
            (started_at_utc,total,passed,failed,errors,slow,average_latency_seconds)
            VALUES (?,?,?,?,?,?,?)""",
            (started, len(results), passed, failed, errors, slow, average),
        )
        run_id = int(cursor.lastrowid)
        connection.executemany(
            """INSERT INTO monitor_checks
            (run_id,name,url,expected_status,actual_status,result,performance_status,
             response_time_seconds,checked_at_utc,error)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            [
                (
                    run_id, item.name, item.url, item.expected_status, item.actual_status,
                    item.result, item.performance_status, item.response_time_seconds,
                    item.checked_at_utc, item.error,
                )
                for item in results
            ],
        )
    return run_id

def get_monitoring_history(
    db_path: Path,
    result_filter: list[str] | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:

    # Validate record limit
    if not 1 <= limit <= 200:
        raise ValueError("limit must be between 1 and 200")

    # Validate result filters
    allowed_results = {"PASS", "FAIL", "ERROR"}

    if result_filter is not None:
        result_filter = [item.strip().upper() for item in result_filter]

        if not result_filter or any(item not in allowed_results for item in result_filter):
            raise ValueError("result_filter must contain PASS, FAIL, or ERROR")

    columns = """
        SELECT id, run_id, name, url, expected_status,
               actual_status, result, performance_status,
               response_time_seconds, checked_at_utc, error
        FROM monitor_checks
    """

    # Build SQL query
    if result_filter is None:
        query = columns + """
            ORDER BY checked_at_utc DESC, id DESC
            LIMIT ?
        """
        params = (limit,)

    else:
        placeholders = ", ".join("?" for _ in result_filter)

        query = columns + f"""
            WHERE result IN ({placeholders})
            ORDER BY checked_at_utc DESC, id DESC
            LIMIT ?
        """

        params = (*result_filter, limit)

    # Execute query
    with _connect(db_path) as connection:
        rows = connection.execute(query, params).fetchall()

    return [dict(row) for row in rows]

def get_dashboard_data(db_path: Path, recent_limit: int = 20, slow_threshold: float = 3.0) -> dict[str, Any]:
    """Return aggregate and recent history; availability counts every attempted check."""
    if not db_path.exists():
        return {"run_count": 0, "check_count": 0, "passed": 0, "failed": 0, "errors": 0,
                "slow": 0, "availability": 0.0, "average_latency": None,
                "endpoints": [], "recent_runs": []}

    with _connect(db_path) as connection:
        totals = connection.execute(
            """SELECT COUNT(*) AS run_count,
                      COALESCE(SUM(total),0) AS check_count,
                      COALESCE(SUM(passed),0) AS passed,
                      COALESCE(SUM(failed),0) AS failed,
                      COALESCE(SUM(errors),0) AS errors,
                      COALESCE(SUM(slow),0) AS slow,
                      (SELECT AVG(response_time_seconds)
                       FROM monitor_checks
                       WHERE response_time_seconds IS NOT NULL) AS average_latency
               FROM monitor_runs"""
        ).fetchone()
        endpoint_rows = connection.execute(
            """SELECT name,url,COUNT(*) AS total,
                      SUM(CASE WHEN result='PASS' THEN 1 ELSE 0 END) AS passed,
                      SUM(CASE WHEN result='FAIL' THEN 1 ELSE 0 END) AS failed,
                      SUM(CASE WHEN result='ERROR' THEN 1 ELSE 0 END) AS errors,
                      SUM(CASE WHEN performance_status='SLOW' THEN 1 ELSE 0 END) AS slow,
                      AVG(response_time_seconds) AS average_latency,
                      MAX(checked_at_utc) AS last_checked
               FROM monitor_checks GROUP BY url,name ORDER BY name"""
        ).fetchall()
        recent_rows = connection.execute(
            """SELECT id,started_at_utc,total,passed,failed,errors,slow,average_latency_seconds
               FROM monitor_runs ORDER BY id DESC LIMIT ?""",
            (recent_limit,),
        ).fetchall()
        trend_rows = connection.execute(
            """SELECT name,url,checked_at_utc,response_time_seconds,result
               FROM monitor_checks ORDER BY checked_at_utc DESC, id DESC LIMIT 200"""
        ).fetchall()

    total_checks = int(totals["check_count"])
    availability = (int(totals["passed"]) / total_checks * 100) if total_checks else 0.0
    endpoints = []
    for row in endpoint_rows:
        count = int(row["total"])
        availability_pct = (int(row["passed"] or 0) / count * 100) if count else 0.0
        avg_latency = row["average_latency"]
        if avg_latency is None:
            latency_score = 0.0
        elif slow_threshold <= 0:
            latency_score = 100.0 if avg_latency == 0 else 0.0
        else:
            latency_score = min(100.0, slow_threshold / max(float(avg_latency), 0.001) * 100.0)
        health_score = round(availability_pct * 0.70 + latency_score * 0.30, 1)
        endpoints.append({
            "name": row["name"], "url": row["url"], "total": count,
            "passed": int(row["passed"] or 0), "failed": int(row["failed"] or 0),
            "errors": int(row["errors"] or 0), "slow": int(row["slow"] or 0),
            "availability": availability_pct, "average_latency": avg_latency,
            "health_score": health_score, "last_checked": row["last_checked"],
        })
    trends_by_url: dict[str, list[dict[str, Any]]] = {}
    for row in reversed(trend_rows):
        trends_by_url.setdefault(row["url"], []).append({
            "name": row["name"], "checked_at_utc": row["checked_at_utc"],
            "response_time_seconds": row["response_time_seconds"], "result": row["result"],
        })
    for endpoint in endpoints:
        endpoint["trend"] = trends_by_url.get(endpoint["url"], [])[-20:]
    recent_runs = [dict(row) for row in recent_rows]
    return {
        "run_count": int(totals["run_count"]), "check_count": total_checks,
        "passed": int(totals["passed"]), "failed": int(totals["failed"]),
        "errors": int(totals["errors"]), "slow": int(totals["slow"]),
        "availability": availability, "average_latency": totals["average_latency"],
        "endpoints": endpoints, "recent_runs": recent_runs,
    }
