from __future__ import annotations
from api_monitor.error_guidance import classify_request_error

import argparse
import csv
import html
import json
import logging
import statistics
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from .history import record_run
from .dashboard import build_dashboard
from .logging_config import configure_logging
from .retention import find_expired_reports, delete_expired_reports


@dataclass
class TestResult:
    name: str
    url: str
    expected_status: int
    actual_status: int | None
    result: str
    performance_status: str
    response_time_seconds: float | None
    checked_at_utc: str
    error: str = ""


def load_cases(path: Path) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot read test case file: {exc}") from exc

    if not isinstance(data, list) or not data:
        raise ValueError("Test case file must contain a non-empty JSON list.")

    for index, case in enumerate(data, start=1):
        if not isinstance(case, dict):
            raise ValueError(f"Test case {index} must be a JSON object.")
        if not isinstance(case.get("name"), str) or not case["name"].strip():
            raise ValueError(f"Test case {index} needs a non-empty name.")
        parsed = urlparse(case.get("url") if isinstance(case.get("url"), str) else "")
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError(f"Test case {index} needs a valid HTTP/HTTPS URL.")
        status = case.get("expected_status")
        if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
            raise ValueError(f"Test case {index} expected_status must be an HTTP status from 100 to 599.")
    return data


def run_check(
    case: dict[str, Any],
    timeout: float = 10.0,
    slow_threshold: float = 3.0,
) -> TestResult:
    checked_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    started = time.perf_counter()
    try:
        response = requests.get(case["url"], timeout=(timeout, timeout))
        elapsed = round(time.perf_counter() - started, 3)
        actual = response.status_code
        result = "PASS" if actual == case["expected_status"] else "FAIL"
        performance = "SLOW" if elapsed > slow_threshold else "NORMAL"
        return TestResult(
            name=case["name"], url=case["url"],
            expected_status=case["expected_status"], actual_status=actual,
            result=result, performance_status=performance,
            response_time_seconds=elapsed, checked_at_utc=checked_at,
        )
    except requests.RequestException as exc:
        elapsed = round(time.perf_counter() - started, 3)
        guidance = classify_request_error(exc)

        return TestResult(
            name=case["name"],
            url=case["url"],
            expected_status=case["expected_status"],
            actual_status=None,
            result="ERROR",
            performance_status="UNKNOWN",
            response_time_seconds=elapsed,
            checked_at_utc=checked_at,
            error=(
                f"{type(exc).__name__}: {exc} | "
                f"Category: {guidance['category']} | "
                f"Explanation: {guidance['explanation']} | "
                f"Suggestions: {'; '.join(guidance['suggestions'])}"
            ),
        )


def write_reports(results: list[TestResult], output_dir: Path, slow_threshold: float = 3.0) -> tuple[Path, Path]:
    if not results:
        raise ValueError("Cannot create reports without test results.")

    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    csv_path = output_dir / f"api_report_{stamp}.csv"
    html_path = output_dir / f"api_report_{stamp}.html"

    with csv_path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(asdict(results[0]).keys()))
        writer.writeheader()
        writer.writerows(asdict(item) for item in results)

    total = len(results)
    passed = sum(item.result == "PASS" for item in results)
    failed = sum(item.result == "FAIL" for item in results)
    errors = sum(item.result == "ERROR" for item in results)
    slow = sum(item.performance_status == "SLOW" for item in results)
    timings = [item.response_time_seconds for item in results if item.response_time_seconds is not None]
    avg_time = statistics.mean(timings) if timings else None
    min_time = min(timings) if timings else None
    max_time = max(timings) if timings else None
    rate = round((passed / total) * 100, 1)
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    rows = []
    for item in results:
        actual = item.actual_status if item.actual_status is not None else "—"
        elapsed = f"{item.response_time_seconds:.3f}" if item.response_time_seconds is not None else "—"
        rows.append(
            "<tr>"
            f"<td>{html.escape(item.name)}</td>"
            f"<td class='url'><a href='{html.escape(item.url, quote=True)}' target='_blank' rel='noopener noreferrer'>{html.escape(item.url)}</a></td>"
            f"<td>{item.expected_status}</td><td>{actual}</td><td>{elapsed}</td>"
            f"<td><span class='pill {item.result.lower()}'>{item.result}</span></td>"
            f"<td><span class='pill {item.performance_status.lower()}'>{item.performance_status}</span></td>"
            f"<td class='{'error' if item.error else 'no-error'}'>{html.escape(item.error) if item.error else '—'}</td></tr>"
        )

    def metric(value: float | None) -> str:
        return f"{value:.3f}s" if value is not None else "—"

    html_doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>API Reliability &amp; Performance Report</title>
<style>
:root{{--bg:#f3f6fb;--ink:#172033;--muted:#64748b;--line:#e2e8f0;--blue:#2457c5}}
*{{box-sizing:border-box}} body{{margin:0;padding:32px;background:var(--bg);color:var(--ink);font-family:Segoe UI,Arial,sans-serif}}
main{{max-width:1450px;margin:auto}} h1{{margin:0 0 8px;font-size:28px}} .muted{{color:var(--muted);font-size:14px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:14px;margin:24px 0}}
.card,.panel{{background:white;border:1px solid var(--line);border-radius:12px;box-shadow:0 2px 8px #0f172a0a}}
.card{{padding:18px}} .label{{font-size:13px;color:var(--muted)}} .value{{font-size:25px;font-weight:700;margin-top:8px}}
.panel{{overflow:hidden}} .panel-title{{padding:18px 20px;border-bottom:1px solid var(--line);font-weight:650}}
.table-wrap{{overflow-x:auto}} table{{width:100%;min-width:1100px;border-collapse:collapse;table-layout:fixed}}
th,td{{padding:13px 15px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line);font-size:13px}}
th{{background:#f8fafc;color:#475569;white-space:nowrap}} tbody tr:last-child td{{border-bottom:0}}
th:nth-child(1){{width:15%}} th:nth-child(2){{width:23%}} th:nth-child(3),th:nth-child(4){{width:7%}}
th:nth-child(5){{width:9%}} th:nth-child(6),th:nth-child(7){{width:9%}} th:nth-child(8){{width:21%}}
.url,.error{{overflow-wrap:anywhere;word-break:break-word}} a{{color:var(--blue);text-decoration:none}}
.pill{{display:inline-block;border-radius:999px;padding:4px 9px;font-size:11px;font-weight:700}}
.pass,.normal{{color:#087443;background:#e8f7ef}} .fail,.error{{color:#b42318}} .fail,.error{{background:#fff0ef}}
.slow{{color:#9a6700;background:#fff5d6}} .unknown{{color:#64748b;background:#f1f5f9}}
footer{{margin-top:16px;color:var(--muted);font-size:12px}}
@media(max-width:700px){{body{{padding:16px}} h1{{font-size:23px}}}}
@media print{{body{{padding:0;background:white}} .card,.panel{{box-shadow:none}}}}
</style></head><body><main>
<h1>API Reliability &amp; Performance Report</h1>
<p class="muted">Generated {html.escape(generated_at)} UTC · Slow threshold: {slow_threshold:.3f}s</p>
<section class="cards">
<div class="card"><div class="label">Total checks</div><div class="value">{total}</div></div>
<div class="card"><div class="label">Passed</div><div class="value">{passed}</div></div>
<div class="card"><div class="label">Failed</div><div class="value">{failed}</div></div>
<div class="card"><div class="label">Errors</div><div class="value">{errors}</div></div>
<div class="card"><div class="label">Slow responses</div><div class="value">{slow}</div></div>
<div class="card"><div class="label">Pass rate</div><div class="value">{rate}%</div></div>
<div class="card"><div class="label">Average latency</div><div class="value">{metric(avg_time)}</div></div>
<div class="card"><div class="label">Min / Max latency</div><div class="value">{metric(min_time)} / {metric(max_time)}</div></div>
</section>
<section class="panel"><div class="panel-title">Endpoint results</div><div class="table-wrap">
<table><thead><tr><th>Test</th><th>Endpoint URL</th><th>Expected</th><th>Actual</th><th>Time</th><th>HTTP result</th><th>Performance</th><th>Error details</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></section>
<footer>PASS/FAIL describes HTTP status. SLOW is an independent latency warning and does not turn a successful HTTP response into a failure.</footer>
</main></body></html>"""
    html_path.write_text(html_doc, encoding="utf-8")
    return csv_path, html_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Monitor HTTP endpoints and report reliability and latency.")
    parser.add_argument("--config", type=Path, default=Path("test_cases.json"))
    parser.add_argument("--output", type=Path, default=Path("reports"))
    parser.add_argument("--timeout", type=float, default=10.0, help="Connect and read timeout in seconds.")
    parser.add_argument("--slow-threshold", type=float, default=3.0, help="Flag successful responses slower than this many seconds.")
    parser.add_argument("--retention-days", type=int, default=None, help="Preview reports older than this many days.")
    parser.add_argument("--apply-retention", action="store_true", help="Delete expired reports; requires --retention-days.")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero")
    if args.slow_threshold < 0:
        parser.error("--slow-threshold cannot be negative")
    if args.retention_days is not None and args.retention_days <= 0:
        parser.error("--retention-days must be greater than zero")
    if args.apply_retention and args.retention_days is None:
        parser.error("--apply-retention requires --retention-days")

    log_path = configure_logging(args.output)
    logger = logging.getLogger("api_monitor")
    logger.info(
        "Monitoring run started | config=%s | timeout=%s | slow_threshold=%s",
        args.config, args.timeout, args.slow_threshold,
    )
    logger.info("Log file: %s", log_path)

    try:
        cases = load_cases(args.config)
    except ValueError as exc:
        logger.error("Configuration error: %s", exc)
        parser.error(str(exc))

    logger.info("Loaded %d endpoint checks", len(cases))
    results = [run_check(case, timeout=args.timeout, slow_threshold=args.slow_threshold) for case in cases]
    for item in results:
        log_method = logger.info if item.result == "PASS" and item.performance_status != "SLOW" else logger.warning
        log_method(
            "Endpoint result | name=%s | result=%s | performance=%s | status=%s | response_time=%s | error_present=%s",
            item.name, item.result, item.performance_status,
            item.actual_status, item.response_time_seconds, bool(item.error),
        )
        print(f"{item.result:5} | {item.performance_status:7} | {item.name} | HTTP {item.actual_status} | {item.response_time_seconds}s")
    csv_path, html_path = write_reports(results, args.output, slow_threshold=args.slow_threshold)
    logger.info("CSV report created: %s", csv_path)
    logger.info("HTML report created: %s", html_path)
    database_path = args.output / "history.sqlite3"
    dashboard_path = args.output / "dashboard.html"
    run_id = record_run(results, database_path)
    logger.info("History recorded | run_id=%s | database=%s", run_id, database_path)
    build_dashboard(database_path, dashboard_path, slow_threshold=args.slow_threshold)
    logger.info("Dashboard updated: %s", dashboard_path)

    if args.retention_days is not None:
        expired_reports = find_expired_reports(args.output, args.retention_days)
        print(f"\nRetention preview: {len(expired_reports)} expired report file(s) found.")
        logger.info("Retention preview | days=%d | eligible_files=%d",
                    args.retention_days, len(expired_reports))

        for report_path in expired_reports:
            print(f"  {report_path.name}")

        if args.apply_retention:
            deleted_reports = delete_expired_reports(args.output, args.retention_days)
            print(f"Retention applied: {len(deleted_reports)} report file(s) deleted.")
            logger.warning("Retention applied | days=%d | deleted_files=%d",
                           args.retention_days, len(deleted_reports))
        else:
            print("Preview only. No files were deleted.")
    logger.info("Monitoring run completed | total=%d | passed=%d | non_passed=%d",
                 len(results), sum(item.result == "PASS" for item in results),
                 sum(item.result != "PASS" for item in results))
    print(f"\nCSV report:       {csv_path}")
    print(f"HTML report:      {html_path}")
    print(f"History database: {database_path}")
    print(f"Dashboard:        {dashboard_path}")
    print(f"Stored run ID:    {run_id}")
    return 1 if any(item.result != "PASS" for item in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
