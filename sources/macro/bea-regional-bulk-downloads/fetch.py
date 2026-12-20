"""Fetch bea-regional-bulk-downloads: BEA Regional Economic Accounts as bulk CSV zips (no API key).

The "Download ZIP Files" page is filled from a JSON list at
  https://apps.bea.gov/regionalcore/data/regional/DownloadZip?csvType=N   (N = 1..4)
and each entry is a zip at https://apps.bea.gov/regional/zip/<Zip>.zip (e.g. CAINC1, SAGDP, SQINC, CAEMP25N).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N tables from the catalogue (plus catalogue.json)
  limit=None -> every table zip, resumable (existing files are skipped)
"""

import json
from pathlib import Path

from ofd import http

LIST = "https://apps.bea.gov/regionalcore/data/regional/DownloadZip"
ZIP = "https://apps.bea.gov/regional/zip/%s.zip"
CSV_TYPES = (1, 2, 3, 4)  # GDP, income/employment, consumer spending, satellite accounts


# Valid zips that the page's list omits (verified live with a HEAD request).
EXTRA = [
    ("CAEMP25N", "Total full-time and part-time employment by NAICS industry, county"),
    ("CAEMP25S", "Total full-time and part-time employment by SIC industry, county"),
    ("CAINC35", "Personal current transfer receipts, county"),
    ("CAINC45", "Farm income and expenses, county"),
]


def catalogue():
    seen = {}
    for t in CSV_TYPES:
        text = http.get_text(LIST, params={"csvType": t})
        data = json.loads(text.replace("//BEA", ""))
        for e in data.get("CSV", []):
            seen.setdefault(e["Zip"], e)
    for z, desc in EXTRA:
        seen.setdefault(z, {"TableId": z, "TableDesc": desc, "Zip": z})
    return list(seen.values())


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cat = catalogue()
    (out_dir / "catalogue.json").write_text(json.dumps(cat, indent=1), encoding="utf-8")
    todo = cat if limit is None else cat[:limit]
    files, total = [str(out_dir / "catalogue.json")], 0
    for e in todo:
        dest = out_dir / ("%s.zip" % e["Zip"])
        if not dest.exists():
            http.download(ZIP % e["Zip"], dest)
        files.append(str(dest))
        total += dest.stat().st_size
    return {
        "files": files,
        "records": len(todo),
        "notes": "%d of %d catalogued tables, %.1f MB compressed" % (len(todo), len(cat), total / 1e6),
    }
