"""Load student rows from Google Sheets (public/shared link), Excel (.xlsx/.xls), or CSV."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests

from app.config import DataSourceConfig


@dataclass
class SheetData:
    """Normalized table returned by data loaders."""

    columns: list[str]
    rows: list[dict[str, str]]
    source_label: str
    available_sheets: list[str]


class DataLoadError(RuntimeError):
    """Raised when loading a Google Sheet or local spreadsheet fails."""


def build_google_sheet_csv_url(url: str) -> str:
    """Convert any common Google Sheets URL into its direct CSV export URL."""
    raw = url.strip()
    if not raw:
        raise DataLoadError("Google Sheet URL is empty.")

    # Already a published CSV link
    if "output=csv" in raw or "format=csv" in raw:
        return raw

    match = re.search(r"/spreadsheets/d/([a-zA-Z0-9_-]+)", raw)
    if not match:
        raise DataLoadError(
            "Could not find a Google Sheet ID in that URL. "
            "Paste a link like https://docs.google.com/spreadsheets/d/<ID>/edit#gid=0"
        )
    sheet_id = match.group(1)

    parsed = urlparse(raw)
    gid = ""
    qs = parse_qs(parsed.query)
    if "gid" in qs and qs["gid"]:
        gid = qs["gid"][0]
    elif parsed.fragment:
        frag_match = re.search(r"gid=(\d+)", parsed.fragment)
        if frag_match:
            gid = frag_match.group(1)

    export_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv"
    if gid:
        export_url += f"&gid={gid}"
    return export_url


def _normalize_headers(raw_headers: list[Any]) -> list[str]:
    """Strip whitespace and deduplicate empty or repeated header names."""
    headers: list[str] = []
    seen: dict[str, int] = {}
    for idx, val in enumerate(raw_headers, start=1):
        name = str(val).strip() if val is not None else ""
        if not name:
            name = f"Column {idx}"
        if name in seen:
            seen[name] += 1
            name = f"{name} ({seen[name]})"
        else:
            seen[name] = 1
        headers.append(name)
    return headers


def _rows_from_matrix(matrix: list[list[Any]], header_row: int) -> tuple[list[str], list[dict[str, str]]]:
    """Convert raw 2D grid rows into normalized headers + list of row dicts."""
    if not matrix:
        raise DataLoadError("The selected sheet is empty.")
    header_idx = max(0, header_row - 1)
    if header_idx >= len(matrix):
        raise DataLoadError(f"Header row {header_row} is beyond the sheet length ({len(matrix)} rows).")

    headers = _normalize_headers(matrix[header_idx])
    rows: list[dict[str, str]] = []
    for raw_row in matrix[header_idx + 1 :]:
        # Skip completely blank rows
        str_vals = [("" if v is None else str(v).strip()) for v in raw_row]
        if not any(str_vals):
            continue
        row_dict: dict[str, str] = {}
        for col_idx, col_name in enumerate(headers):
            row_dict[col_name] = str_vals[col_idx] if col_idx < len(str_vals) else ""
        rows.append(row_dict)
    return headers, rows


def load_google_sheet(url: str, header_row: int = 1, timeout_sec: int = 25) -> SheetData:
    """Download and parse a shared Google Sheet via CSV export."""
    csv_url = build_google_sheet_csv_url(url)
    try:
        resp = requests.get(
            csv_url,
            timeout=timeout_sec,
            headers={"User-Agent": "StudentCardAutomator/1.0"},
            allow_redirects=True,
        )
    except requests.RequestException as exc:
        raise DataLoadError(f"Network error loading Google Sheet: {exc}") from exc

    if resp.status_code in (401, 403):
        raise DataLoadError(
            "Access denied by Google Sheets. Open the sheet -> Share -> set General access "
            "to 'Anyone with the link (Viewer)', or download it as .xlsx/.csv and use Local File mode."
        )
    if resp.status_code != 200:
        raise DataLoadError(f"Google Sheets returned HTTP {resp.status_code}. Check the URL and sharing settings.")

    content_type = resp.headers.get("Content-Type", "").lower()
    text = resp.content.decode("utf-8-sig", errors="replace")
    if "text/html" in content_type or text.lstrip().lower().startswith("<!doctype html"):
        raise DataLoadError(
            "Google returned a sign-in HTML page instead of CSV data. "
            "Make sure the Google Sheet is shared as 'Anyone with the link can view' "
            "(or File -> Download -> Microsoft Excel .xlsx and load it locally)."
        )

    reader = csv.reader(io.StringIO(text))
    matrix = [row for row in reader]
    headers, rows = _rows_from_matrix(matrix, header_row=header_row)
    return SheetData(
        columns=headers,
        rows=rows,
        source_label=f"Google Sheet ({len(rows)} rows)",
        available_sheets=["Sheet"],
    )


def list_excel_sheets(file_path: str | Path) -> list[str]:
    """Return worksheet tab names for an Excel file."""
    path = Path(file_path)
    if path.suffix.lower() in (".csv", ".tsv"):
        return ["CSV"]
    import openpyxl

    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


def load_local_file(file_path: str | Path, sheet_name: str = "", header_row: int = 1) -> SheetData:
    """Load student rows from a local CSV, TSV, or Excel (.xlsx/.xlsm) file."""
    path = Path(file_path)
    if not path.exists():
        raise DataLoadError(f"File not found: {path}")

    suffix = path.suffix.lower()
    if suffix in (".csv", ".tsv"):
        delimiter = "\t" if suffix == ".tsv" else ","
        raw = path.read_bytes()
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            text = raw.decode("utf-8", errors="replace")
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        matrix = [row for row in reader]
        headers, rows = _rows_from_matrix(matrix, header_row=header_row)
        return SheetData(
            columns=headers,
            rows=rows,
            source_label=f"{path.name} ({len(rows)} rows)",
            available_sheets=[path.stem],
        )

    if suffix in (".xlsx", ".xlsm", ".xltx"):
        try:
            import openpyxl
        except ImportError as exc:
            raise DataLoadError("openpyxl is required to read Excel files. Install requirements.txt.") from exc

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            sheet_names = list(wb.sheetnames)
            chosen = sheet_name if sheet_name in sheet_names else sheet_names[0]
            ws = wb[chosen]
            matrix = []
            for row in ws.iter_rows(values_only=True):
                matrix.append(list(row))
        finally:
            wb.close()

        headers, rows = _rows_from_matrix(matrix, header_row=header_row)
        return SheetData(
            columns=headers,
            rows=rows,
            source_label=f"{path.name} [{chosen}] ({len(rows)} rows)",
            available_sheets=sheet_names,
        )

    raise DataLoadError(f"Unsupported file type '{suffix}'. Use .csv, .tsv, or .xlsx.")


def load_data_source(config: DataSourceConfig) -> SheetData:
    """Load data according to a DataSourceConfig."""
    if config.source_type == "google_sheet":
        return load_google_sheet(config.google_sheet_url, header_row=config.header_row)
    return load_local_file(
        config.local_file_path,
        sheet_name=config.sheet_name,
        header_row=config.header_row,
    )


def slice_rows(
    rows: list[dict[str, str]],
    start_row: int = 1,
    end_row: int = 0,
) -> list[tuple[int, dict[str, str]]]:
    """Return 1-indexed (row_number, row_dict) tuples within the configured range."""
    start_idx = max(0, start_row - 1)
    end_idx = len(rows) if end_row <= 0 else min(len(rows), end_row)
    return [(idx + 1, rows[idx]) for idx in range(start_idx, end_idx)]


def get_row_identifier(row_number: int, row: dict[str, str], id_column: str) -> str:
    """Compute a stable unique key for tracking completed rows."""
    if id_column and row.get(id_column, "").strip():
        return row[id_column].strip()
    return f"row_{row_number}"
