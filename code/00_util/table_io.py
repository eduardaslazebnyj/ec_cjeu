"""
Reading and writing the pipeline's tables, and small value helpers.

All tables are read as text: every cell is a string, empty cells are ``""``
(not NaN), and strings such as "NA" or "null" stay as they are. Numbers,
dates and identifiers are therefore never reinterpreted on the way in.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import pandas as pd

__all__ = [
    "read_table", "write_table", "export_tables", "format_workbook",
    "sanitize_for_excel", "EXCEL_CELL_LIMIT",
    "utc_now_iso", "sha256_file", "sha256_text", "json_safe",
    "clean_cell", "collapse_whitespace", "is_blank", "first_nonempty",
    "ordered_unique", "as_bool", "parse_json_list",
]

EXCEL_CELL_LIMIT = 32_767
EXCEL_SHEET_NAME_LIMIT = 31

# Characters openpyxl refuses to write (control characters except tab/newline/CR).
try:
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE as _ILLEGAL_EXCEL_CHARS
except Exception:  # pragma: no cover
    _ILLEGAL_EXCEL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

_BLANK_STRINGS = {"", "nan", "none", "<na>", "nat"}


# --------------------------------------------------------------------------
# Tables
# --------------------------------------------------------------------------

def read_table(
    path: Path | str,
    *,
    sheet_name: str | int = 0,
    required_columns: Iterable[str] | None = None,
) -> pd.DataFrame:
    """Read a .csv, .xlsx/.xls or .jsonl table with every cell as text.

    Column names are stripped of surrounding whitespace. ``required_columns``
    raises a ``ValueError`` naming any that are missing.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Required table is missing: {path}")

    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xlsm", ".xls"}:
        frame = pd.read_excel(path, sheet_name=sheet_name, dtype=str, keep_default_na=False)
    elif suffix == ".jsonl":
        frame = pd.read_json(path, orient="records", lines=True, dtype=False)
        frame = frame.astype(object).where(frame.notna(), "").astype(str)
    else:
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, low_memory=False)

    frame.columns = [str(column).strip() for column in frame.columns]

    if required_columns is not None:
        missing = sorted(set(required_columns) - set(frame.columns))
        if missing:
            raise ValueError(f"{path.name} is missing required columns: {missing}")
    return frame


def sanitize_for_excel(frame: pd.DataFrame) -> pd.DataFrame:
    """Copy of ``frame`` with characters Excel cannot store removed.

    Raises ``ValueError`` if a text cell is longer than Excel's limit of
    32,767 characters, naming the column, instead of letting Excel cut it.
    """
    clean = frame.copy()
    for column in clean.columns:
        # Text columns are "object" in pandas 2 and "str" in pandas 3.
        dtype = clean[column].dtype
        if not (pd.api.types.is_object_dtype(dtype) or pd.api.types.is_string_dtype(dtype)):
            continue
        clean[column] = clean[column].map(
            lambda value: _ILLEGAL_EXCEL_CHARS.sub("", value) if isinstance(value, str) else value
        )
        too_long = clean[column].map(lambda v: isinstance(v, str) and len(v) > EXCEL_CELL_LIMIT)
        if too_long.any():
            raise ValueError(
                f"Column {column!r} has {int(too_long.sum())} cell(s) longer than "
                f"{EXCEL_CELL_LIMIT:,} characters; Excel would truncate them. "
                "Shorten the column or write a .csv instead."
            )
    return clean


def write_table(
    frame: pd.DataFrame | dict[str, pd.DataFrame],
    path: Path | str,
    *,
    sheet_name: str = "data",
) -> Path:
    """Write a table to .csv (UTF-8) or .xlsx, creating the folder first.

    For .xlsx, pass a dict ``{sheet_name: frame}`` to write several sheets.
    Text is cleaned with ``sanitize_for_excel``. Returns the path written.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        if isinstance(frame, dict):
            raise ValueError("A .csv file holds one table; pass a DataFrame.")
        frame.to_csv(path, index=False, encoding="utf-8")
        return path

    if suffix not in {".xlsx", ".xlsm"}:
        raise ValueError(f"Unsupported table format: {path.suffix} (use .csv or .xlsx)")

    sheets = frame if isinstance(frame, dict) else {sheet_name: frame}
    # Check every sheet before opening the file, so a bad cell leaves no
    # half-written workbook behind.
    clean_sheets = {str(name)[:EXCEL_SHEET_NAME_LIMIT]: sanitize_for_excel(sheet) for name, sheet in sheets.items()}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for name, sheet in clean_sheets.items():
            sheet.to_excel(writer, index=False, sheet_name=name)
    return path


def format_workbook(path: Path | str, *, width_sample_rows: int = 150, max_width: int = 50) -> None:
    """Make a saved workbook easy to read: bold header, filter, frozen first
    row, column widths from the first rows, wrapped text for long cells."""
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font

    workbook = load_workbook(path)
    for sheet in workbook.worksheets:
        sheet.freeze_panes = "A2"
        if sheet.max_row >= 1 and sheet.max_column >= 1:
            sheet.auto_filter.ref = sheet.dimensions
            for cell in sheet[1]:
                cell.font = Font(bold=True)
        for column in sheet.columns:
            values = [str(cell.value or "") for cell in column[:width_sample_rows]]
            width = max((len(v) for v in values), default=8) + 2
            sheet.column_dimensions[column[0].column_letter].width = min(max(width, 10), max_width)
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and len(cell.value) > 80:
                    cell.alignment = Alignment(vertical="top", wrap_text=True)
    workbook.save(path)


def export_tables(
    sheets: dict[str, pd.DataFrame],
    xlsx_path: Path | str,
    csv_paths: dict[str, Path | str] | None = None,
) -> list[Path]:
    """Write the same tables as CSV files and as one formatted workbook.

    ``sheets`` maps sheet names to tables, in sheet order; ``csv_paths`` maps
    some of those names to CSV files. The CSVs are the machine-readable
    release (UTF-8, comma-separated, quoted where needed); the workbook is
    the copy for reading in Excel. Both come from the same tables, so they
    cannot disagree. Returns the paths written.
    """
    written = []
    for name, csv_path in (csv_paths or {}).items():
        written.append(write_table(sheets[name], csv_path))
    written.append(write_table(sheets, xlsx_path))
    format_workbook(xlsx_path)
    return written


# --------------------------------------------------------------------------
# Provenance
# --------------------------------------------------------------------------

def utc_now_iso() -> str:
    """Current UTC time to the second, e.g. ``2026-12-17T13:52:04+00:00``."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_file(path: Path | str, chunk_size: int = 1024 * 1024) -> str:
    """SHA-256 of a file's bytes, as 64 lower-case hex characters."""
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    """SHA-256 of a string encoded as UTF-8."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def json_safe(value: Any) -> Any:
    """Convert a value so ``json.dumps`` accepts it.

    NaN/NA become ``None``, paths become ``/``-separated strings, sets and
    tuples become lists, dict keys become strings, anything else unknown
    becomes ``str(value)``.
    """
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (str, int)):
        return value
    if isinstance(value, float):
        return None if pd.isna(value) else value
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item) for item in value]
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(value, "item"):  # numpy scalars
        try:
            return json_safe(value.item())
        except Exception:
            pass
    return str(value)


# --------------------------------------------------------------------------
# Cell values
# --------------------------------------------------------------------------

def is_blank(value: Any) -> bool:
    """True for None, NaN/NA and strings that are empty or "nan"/"none"/"<NA>"."""
    if value is None:
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        return False
    return isinstance(value, str) and value.strip().lower() in _BLANK_STRINGS


def clean_cell(value: Any) -> str:
    """One table cell as a single trimmed line of text.

    Non-breaking spaces and runs of whitespace (including newlines) become
    one space; blank values become ``""``. Use this for metadata cells, not
    for document text (see ``text_extraction.clean_document_text``).
    """
    if is_blank(value):
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\u00a0", " ")).strip()


def collapse_whitespace(value: Any) -> str:
    """Alias of ``clean_cell`` for use on short text snippets."""
    return clean_cell(value)


def first_nonempty(*values: Any) -> str:
    """First value that is not blank, as a trimmed string; ``""`` if none."""
    for value in values:
        if not is_blank(value):
            return str(value).strip()
    return ""


def ordered_unique(values: Iterable[Any]) -> list[str]:
    """Non-blank values cleaned with ``clean_cell``, first occurrence kept."""
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        text = clean_cell(value)
        if text and text not in seen:
            seen.add(text)
            out.append(text)
    return out


def as_bool(values: pd.Series | Any) -> pd.Series | bool:
    """Interpret "true"/"1"/"yes"/"y" (any case) as True, everything else False.

    Works on a pandas Series or on a single value.
    """
    truthy = {"true", "1", "yes", "y"}
    if isinstance(values, pd.Series):
        return values.astype(str).str.strip().str.lower().isin(truthy)
    return str(values).strip().lower() in truthy


def parse_json_list(value: Any) -> list[Any]:
    """A JSON-encoded list stored in a cell, as a Python list.

    Lists are returned unchanged; blank or unparseable cells give ``[]``;
    a JSON value that is not a list is wrapped in a one-item list.
    """
    if isinstance(value, list):
        return value
    if is_blank(value):
        return []
    try:
        parsed = json.loads(str(value))
    except (TypeError, ValueError):
        return []
    return parsed if isinstance(parsed, list) else [parsed]
