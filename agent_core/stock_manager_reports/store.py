"""Versioned storage for the stock manager's daily stock report — one
file per real report date, never overwritten by a LATER date's import
(STEP 2's own "never overwrite history" requirement). Re-importing the
SAME date is idempotent by design: it replaces only that date's own
file, which is the correct behavior for a corrected same-day re-send,
not a history loss.
"""
from __future__ import annotations

import json
import shutil
from datetime import date as _date, datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_STORE_DIR = Path(__file__).resolve().parents[2] / "data" / "stock_manager_reports"


class StockReportStore:
    def __init__(self, store_dir: Path | str = DEFAULT_STORE_DIR) -> None:
        self._store_dir = Path(store_dir)
        self._stock_dir = self._store_dir / "stock"
        self._raw_dir = self._store_dir / "raw"

    def save_report(
        self,
        report_date: _date,
        items: list[dict[str, Any]],
        source_file_name: str,
        source_path: str | Path | None = None,
        uploaded_by: str | None = None,
    ) -> dict[str, Any]:
        """Writes data/stock_manager_reports/stock/<YYYY-MM-DD>.json —
        the parsed+resolved items for that real report date — and, when
        `source_path` is given, a copy of the raw workbook at
        .../raw/<YYYY-MM-DD>.xlsx for audit. Re-saving the SAME date
        overwrites only that date's own two files."""
        self._stock_dir.mkdir(parents=True, exist_ok=True)
        date_str = report_date.isoformat()
        record = {
            "report_date": date_str,
            "source_file_name": source_file_name,
            "uploaded_by": uploaded_by,
            "ingested_at": datetime.now(timezone.utc).isoformat(),
            "item_count": len(items),
            "items": items,
        }
        target = self._stock_dir / f"{date_str}.json"
        tmp = target.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(record, f, indent=2, ensure_ascii=False, default=str)
        tmp.replace(target)

        if source_path is not None:
            self._raw_dir.mkdir(parents=True, exist_ok=True)
            suffix = Path(source_file_name).suffix or ".xlsx"
            shutil.copyfile(source_path, self._raw_dir / f"{date_str}{suffix}")

        return record

    def get_report(self, report_date: _date) -> dict[str, Any] | None:
        target = self._stock_dir / f"{report_date.isoformat()}.json"
        if not target.exists():
            return None
        try:
            with open(target, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

    def list_report_dates(self) -> list[_date]:
        if not self._stock_dir.exists():
            return []
        dates = []
        for p in self._stock_dir.glob("*.json"):
            try:
                dates.append(_date.fromisoformat(p.stem))
            except ValueError:
                continue
        return sorted(dates)

    def get_latest_report(self) -> dict[str, Any] | None:
        dates = self.list_report_dates()
        if not dates:
            return None
        return self.get_report(dates[-1])


_STORE: StockReportStore | None = None


def get_stock_report_store() -> StockReportStore:
    global _STORE
    if _STORE is None:
        _STORE = StockReportStore()
    return _STORE


def reset_stock_report_store() -> None:
    """Test-only — forces the next get_stock_report_store() call to
    build a fresh instance."""
    global _STORE
    _STORE = None
