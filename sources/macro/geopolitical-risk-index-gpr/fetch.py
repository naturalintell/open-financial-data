"""Fetch geopolitical-risk-index-gpr: Caldara-Iacoviello Geopolitical Risk (GPR) indices.

The GPR index counts the share of articles in 10 major newspapers mentioning geopolitical tensions (wars, terrorism, threats),
monthly since 1900 (data_gpr_export) and daily since 1985 (data_gpr_daily_recent), with threat/act sub-indices, country-specific
indices (about 25 countries) and the news-based events behind big spikes. Files are .xls/.dta and are saved raw.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N files (daily recent file first)
  limit=None -> all four published files
"""

from pathlib import Path

from ofd import http

BASE = "https://www.matteoiacoviello.com/gpr_files/"
FILES = ["data_gpr_daily_recent.xls", "data_gpr_export.xls", "data_gpr_daily_recent.dta", "data_gpr_export.dta", "log.txt"]


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for name in FILES[:limit] if limit else FILES:
        dest = out / name
        if not dest.exists():
            url = (
                "https://raw.githubusercontent.com/iacoviel/iacoviel.github.io/master/gpr_files/log.txt"
                if name == "log.txt"
                else BASE + name
            )
            http.download(url, dest)
        files.append(str(dest))
        total += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d files, %d bytes" % (len(files), total)}
