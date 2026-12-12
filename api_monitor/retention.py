from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

_REPORT_PATTERN = re.compile(
    r"^api_report_(\d{8}_\d{6})\.(csv|html)$"
)


def find_expired_reports(
    output_dir: Path,
    retention_days: int,
    now: datetime | None = None,
) -> list[Path]:
    """Find expired timestamped CSV/HTML reports without deleting them."""

    if isinstance(retention_days, bool) or not isinstance(retention_days, int):
        raise ValueError("retention_days must be a positive integer.")

    if retention_days <= 0:
        raise ValueError("retention_days must be a positive integer.")

    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    else:
        current_time = current_time.astimezone(timezone.utc)

    cutoff = current_time - timedelta(days=retention_days)
    directory = Path(output_dir)

    if not directory.is_dir():
        return []

    expired: list[Path] = []

    for path in directory.iterdir():
        if not path.is_file():
            continue

        match = _REPORT_PATTERN.fullmatch(path.name)
        if match is None:
            continue

        try:
            report_time = datetime.strptime(
                match.group(1), "%Y%m%d_%H%M%S"
            ).replace(tzinfo=timezone.utc)
        except ValueError:
            continue

        if report_time < cutoff:
            expired.append(path)

    return sorted(expired)


def delete_expired_reports(
    output_dir: Path,
    retention_days: int,
    now: datetime | None = None,
) -> list[Path]:
    """Delete only eligible timestamped CSV/HTML reports when explicitly called."""

    directory = Path(output_dir).resolve()
    expired = find_expired_reports(directory, retention_days, now)
    deleted: list[Path] = []

    for path in expired:
        if _REPORT_PATTERN.fullmatch(path.name) is None:
            continue

        if path.parent.resolve() != directory:
            continue

        path.unlink()
        deleted.append(path)

    return deleted

