# Python API Monitoring & Reporting Tool

A small Python portfolio project that checks configured HTTP endpoints, compares actual and expected status codes, records response times, generates CSV and HTML reports, maintains a local SQLite history, and renders a historical dashboard.

## Project Screenshots

### Historical Monitoring Dashboard

![API Historical Intelligence Dashboard](docs/images/dashboard.png)

### API Monitoring Report

![Generated API Monitoring Report](docs/images/api-report.PNG)

## Features

- JSON-driven endpoint configuration
- HTTP status validation
- Request timeout and network-error handling with **error classification and troubleshooting guidance**
- Response-time measurement with an independent `SLOW` performance warning
- Timestamped CSV and HTML reports
- HTML escaping for report content
- Persistent SQLite run/check history and a refreshed historical dashboard
- Rotating file logging
- Optional retention (preview/apply) for old timestamped reports
- Optional Windows scheduled monitoring
- Unit tests using mocked HTTP responses (no internet required)

## Requirements

- Python 3.10+
- `requests`

## Run on Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m api_monitor.checker
```

If PowerShell blocks activation, run the commands without activation using:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m api_monitor.checker
```

## Configuration

Edit `test_cases.json`. Each entry requires:

- `name`: readable test name
- `url`: HTTP or HTTPS endpoint
- `expected_status`: expected HTTP status code (100-599)

Example:

```json
[
  {"name": "Example API", "url": "https://example.com", "expected_status": 200}
]
```

## Output

Reports are saved under `reports/` with timestamped CSV and HTML filenames. Each run also updates `reports/history.sqlite3` and `reports/dashboard.html`, and writes logs to `reports/logs/monitor.log`.

## Command-line options

```powershell
python -m api_monitor.checker --config test_cases.json --output reports --timeout 10 --slow-threshold 3
```

| Option | Default | Purpose |
|---|---|---|
| `--config` | `test_cases.json` | Endpoint test-case file |
| `--output` | `reports` | Directory for reports, database and logs |
| `--timeout` | `10.0` | Connect and read timeout in seconds |
| `--slow-threshold` | `3.0` | Flag successful responses slower than this many seconds |
| `--retention-days` | none | Preview timestamped reports older than N days |
| `--apply-retention` | off | Delete expired timestamped reports (requires `--retention-days`) |

## Error classification

When a request raises `requests` exception, the monitor records the check as `ERROR` and classifies the cause with a category, a short explanation, and troubleshooting suggestions. The classification is produced by `api_monitor/error_guidance.py` (`classify_request_error`) and the resulting guidance is stored in the `error` field of the check and shown in the report's **Error details** column.

Supported categories:

| Category | Trigger | Typical causes |
|---|---|---|
| `DNS_RESOLUTION_FAILURE` | Message contains "name resolution" / "failed to resolve" | Wrong hostname, broken DNS, no internet |
| `CONNECTION_TIMEOUT` | `requests.exceptions.ConnectTimeout` | Server unreachable, firewall, slow network |
| `READ_TIMEOUT` | `requests.exceptions.ReadTimeout` | Server accepted the connection but responded too slowly |
| `CONNECTION_ERROR` | `requests.exceptions.ConnectionError` | Service down, wrong port, connection refused |
| `UNKNOWN_REQUEST_ERROR` | Any other `requests.exceptions.RequestException` | Unexpected failures requiring further investigation |

Each category carries suggestions such as checking URL spelling, DNS, internet connectivity, server availability, and firewall restrictions. Classification is keyword/type based and is a troubleshooting aid, not a definitive root-cause analysis.

## Result and performance status

Two independent statuses are reported per check:

- **HTTP result**: `PASS` (status matches expected), `FAIL` (status differs), or `ERROR` (request failed).
- **Performance status**: `NORMAL`, or `SLOW` when a successful response exceeds the slow threshold.

`SLOW` is a warning and never converts a successful HTTP `PASS` into a failure. These are single-run observations, not historical percentiles or service-level guarantees.

## Historical Monitoring and Dashboard

Each monitor execution appends a run and its endpoint results to a local SQLite database:

- `reports/history.sqlite3` - persistent run and check history
- `reports/dashboard.html` - refreshed historical dashboard
- Timestamped CSV and HTML files - retained single-run reports

```powershell
python -m api_monitor.checker
```

Open `reports/dashboard.html` in a browser. You can also rebuild the dashboard without making new network requests:

```powershell
python -m api_monitor.dashboard
```

The dashboard reports observed check-success availability per endpoint, average recorded latency, slow responses, failures, errors, and recent runs. Availability counts every attempted check in its denominator; a failed status or network error counts as unavailable. This is a monitoring indicator, not an SLA or a guarantee of service uptime.

The SQLite history stays on the local machine and is excluded from version control. Back up `reports/history.sqlite3` if you need to preserve history when moving the project. Do not commit customer endpoint credentials or sensitive URLs to a public repository.


## FastAPI REST API

The project also exposes monitoring functionality through a REST API built with FastAPI.

### Start the API server

From the project root, activate the virtual environment and run:

```powershell
python -m uvicorn api_monitor.api:app --reload
```

The API server runs locally at:

`http://127.0.0.1:8000`

Interactive API documentation is available at:

`http://127.0.0.1:8000/docs`

### Available endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Check API service health |
| POST | `/monitor/run` | Execute configured endpoint monitoring |
| GET | `/monitor/history` | Retrieve individual monitoring check records |

### Monitoring history

The history endpoint supports optional result filtering and record limits.

Examples:

```powershell
# Retrieve the latest 50 monitoring checks
Invoke-RestMethod "http://127.0.0.1:8000/monitor/history"

# Retrieve only successful checks
Invoke-RestMethod "http://127.0.0.1:8000/monitor/history?result=PASS"

# Retrieve failed checks
Invoke-RestMethod "http://127.0.0.1:8000/monitor/history?result=FAIL"

# Retrieve network or request errors
Invoke-RestMethod "http://127.0.0.1:8000/monitor/history?result=ERROR"

# Retrieve both failed checks and errors
Invoke-RestMethod "http://127.0.0.1:8000/monitor/history?result=FAIL,ERROR"

# Retrieve 20 failed checks or errors
Invoke-RestMethod "http://127.0.0.1:8000/monitor/history?result=FAIL,ERROR&limit=20"
```

Supported result values:

- `PASS` — Expected HTTP status received.
- `FAIL` — Actual HTTP status differs from expected status.
- `ERROR` — Request failed due to a connection, timeout, or other request error.

The `limit` parameter defaults to 50 and accepts values from 1 to 200.

Invalid result filters and out-of-range limits return HTTP 422.

### History response format

The endpoint returns individual monitoring check records:

```json
{
  "status": "success",
  "count": 2,
  "checks": [
    {
      "id": 1,
      "run_id": 101,
      "name": "Example API",
      "result": "PASS"
    }
  ]
}
```

The response includes individual check details such as endpoint name, URL, expected and actual HTTP status, result, performance status, response time, timestamp, and error details.

The API history endpoint returns check-level records rather than the run-level summaries used by the historical dashboard.


## Performance v4: response trends, endpoint health score, scheduled checks

The dashboard includes up to 20 recent response-time samples per endpoint and an endpoint health score. The score is a directional portfolio indicator:

- 70% observed availability
- 30% latency score, capped at 100 and scaled against the slow threshold (default 3 seconds)

This is not an industry-standard rating or an SLA. Interpret it cautiously when the sample count is small.

## Logging

Each run configures a rotating file logger at `reports/logs/monitor.log`:

- Rotation at about 1 MB per file, keeping up to 5 backups (`monitor.log.1` ... `monitor.log.5`)
- Format: `timestamp | level | logger | message`

## Report retention

Old timestamped reports can be previewed and optionally deleted:

```powershell
# Preview only (no files changed)
python -m api_monitor.checker --retention-days 30

# Delete matches
python -m api_monitor.checker --retention-days 30 --apply-retention
```

Retention only matches files named `api_report_YYYYMMDD_HHMMSS.(csv|html)`. Other files in the output directory (database, dashboard, logs) are never touched.

## Testing

```powershell
python -m unittest discover -s tests -v
```


The suite (40 tests) covers configuration validation, HTTP status handling, timeout/connection/DNS error classification, report generation, history persistence and filtering, API endpoint behavior, dashboard rendering, health scoring, and retention behavior. All HTTP calls in the unit tests are mocked, so no internet access is required.


## Scheduling (optional, Windows)

From PowerShell in the project root, register a task every 5 minutes:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\register_monitor_task.ps1 -IntervalMinutes 5
```

The task runs as the current Windows user only while that user is logged on. Registration is optional and is never automatic. To remove it:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\unregister_monitor_task.ps1
```

Scheduled runs append to the same SQLite history and refresh the dashboard.

### v4.0.1 — SQLite Reliability Fix

SQLite connections are explicitly committed/rolled back and always closed, preventing Windows file-lock errors during test cleanup and normal repeated dashboard reads. A regression test checks that the database file can be renamed immediately after history operations.

## Limitations

- This is a basic HTTP endpoint checker, not a full API test framework.
- It currently uses GET requests only.
- It does not validate response schemas, authentication flows, payload correctness, or service-level objectives.
- Error classification is heuristic (exception type plus message keywords), not authoritative root-cause analysis.
- It does not send notifications or alerts; results are written to reports, history, and logs only.
- Live endpoint results depend on network access and the availability of the external services.

## Portfolio description


Built a Python API monitoring tool with a FastAPI REST interface. The application reads endpoint test cases from JSON, validates HTTP status codes, measures response times, classifies request failures with actionable guidance, persists monitoring history to SQLite, supports result-filtered history retrieval, renders a historical dashboard with trends and a health score, and generates timestamped CSV/HTML reports. Added rotating logs, optional report retention, and 40 automated unit tests.


## Security

Do not place credentials, OAuth tokens, real customer data, payroll files, or private business records in this repository. Use synthetic test data for demonstrations. The `.gitignore` excludes `.env` files, credentials, databases, reports, and logs; `reports/` is never committed.