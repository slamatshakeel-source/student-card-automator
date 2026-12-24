"""Persistent completion history and CSV/Excel run report exporter."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from app.config import HISTORY_DIR, REPORTS_DIR, ensure_dirs, sanitize_filename


@dataclass
class RunRecord:
    """Outcome record for a single student row."""

    row_number: int
    row_id: str
    student_name: str
    status: str  # "success" | "failed" | "skipped"
    message: str
    photo_path: str = ""
    timestamp: str = ""

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class HistoryStore:
    """Tracks completed row IDs per profile so interrupted batches can resume safely."""

    def __init__(self, profile_name: str) -> None:
        ensure_dirs()
        self.profile_name = profile_name
        self.path = HISTORY_DIR / f"{sanitize_filename(profile_name).lower()}_history.json"
        self._data: dict[str, dict[str, Any]] = {}
        self.load()

    def load(self) -> None:
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    self._data = loaded
            except (json.JSONDecodeError, OSError):
                self._data = {}
        else:
            self._data = {}

    def save(self) -> None:
        ensure_dirs()
        self.path.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")

    def is_completed(self, row_id: str) -> bool:
        entry = self._data.get(row_id)
        return bool(entry and entry.get("status") == "success")

    def mark(self, record: RunRecord) -> None:
        self._data[record.row_id] = asdict(record)
        self.save()

    def clear(self) -> None:
        self._data = {}
        if self.path.exists():
            self.path.unlink()

    def completed_count(self) -> int:
        return sum(1 for v in self._data.values() if v.get("status") == "success")

    def all_records(self) -> dict[str, dict[str, Any]]:
        return dict(self._data)


def export_run_report(records: list[RunRecord], profile_name: str, out_path: str | Path | None = None) -> Path:
    """Export batch run records to CSV or Excel (.xlsx)."""
    ensure_dirs()
    if out_path is None:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = REPORTS_DIR / f"{sanitize_filename(profile_name).lower()}_report_{stamp}.csv"
    else:
        target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    headers = ["Timestamp", "Row #", "ID", "Student", "Status", "Message", "Processed Photo"]
    rows = [
        [r.timestamp, r.row_number, r.row_id, r.student_name, r.status, r.message, r.photo_path]
        for r in records
    ]

    if target.suffix.lower() == ".xlsx":
        import openpyxl

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Run Report"
        ws.append(headers)
        for row in rows:
            ws.append(row)
        wb.save(target)
    else:
        with target.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows(rows)

    return target
