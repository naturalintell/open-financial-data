"""Fetch ofr-financial-stress-index: OFR Financial Stress Index (daily composite, five categories, three regions).

GET https://www.financialresearch.gov/financial-stress-index/data/fsi.csv
One keyless CSV, daily since 2000-01-03: composite OFR FSI, contributions by category (credit, equity valuation,
safe assets, funding, volatility) and by region (US, other advanced economies, emerging markets).

fetch(out_dir, limit=None)
  limit=N    -> sample: the whole file is only ~0.5 MB, so the same download is kept but the saved copy is cut to the
                header plus the last N rows
  limit=None -> full CSV
"""

from pathlib import Path

from ofd import http

URL = "https://www.financialresearch.gov/financial-stress-index/data/fsi.csv"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    text = http.get_text(URL)
    if not text.startswith("Date,"):
        raise RuntimeError("unexpected response, not the FSI CSV: %r" % text[:80])
    lines = text.strip().splitlines()
    rows = lines[1:]
    if limit is not None:
        rows = rows[-limit:]
    dest = out_dir / "fsi.csv"
    dest.write_text("\n".join([lines[0]] + rows) + "\n", encoding="utf-8")
    return {"files": [str(dest)], "records": len(rows), "notes": "%d daily rows, %s to %s" % (len(rows), rows[0][:10], rows[-1][:10])}
