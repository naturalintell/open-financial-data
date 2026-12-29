"""Download YieldScope's two 2026 stablecoin rate CSVs. The limit counts files."""

import csv
from pathlib import Path

from ofd.kit import huggingface

REPO = "Yieldscope/stablecoin-yield-rates-with-safety-grades"
# The two releases use different rate columns and conventions. Preserve both as published.
EDITIONS = (
    ("stablecoin_flexible_rates.csv", "apy_percent"),
    ("stablecoin_flexible_rates_2026-12-21_27.csv", "annual_rate_pct"),
)


def fetch(out_dir, limit=None):
    files, records = [], 0
    for name, rate_column in EDITIONS[:limit]:
        path = huggingface.download_file(REPO, name, Path(out_dir) / name)
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = csv.DictReader(f)
            required = {"date", "platform_slug", "asset", rate_column, "safety_grade"}
            if not required.issubset(rows.fieldnames or []):
                raise ValueError(f"Unexpected columns in {name}")
            count = sum(1 for _ in rows)
            if not count:
                raise ValueError(f"No observations in {name}")
        records += count
        files.append(path)
    return {"files": files, "records": records, "notes": "Daily venue-asset quotes, kept separate by edition."}
