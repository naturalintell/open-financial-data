"""Fetch au-ato-corporate-tax-transparency: ATO corporate tax transparency reports, public CbC reports and voluntary code signatories.

Three CKAN datasets on data.gov.au published by the Australian Taxation Office:
  corporate-transparency                 one XLSX per income year 2013-14..2024-25 (entity name, ABN, total income, taxable income, tax payable)
  public-country-by-country-reporting    the ATO's republication of public CbC data of large multinationals
  voluntary-tax-transparency-code        list of Code adopters

fetch(out_dir, limit=None)
  limit=N    -> N resource files (newest first, across the three datasets)
  limit=None -> every resource (about 14 XLSX files, about 5 MB)
"""

import json
import re
from pathlib import Path

from ofd import http

API = "https://data.gov.au/data/api/3/action/package_show"
DATASETS = ["corporate-transparency", "public-country-by-country-reporting", "voluntary-tax-transparency-code"]


def resources():
    out = []
    for name in DATASETS:
        pkg = http.get_json(API, params={"id": name})["result"]
        for r in pkg.get("resources", []):
            fmt = (r.get("format") or "").lower()
            if "xls" in fmt or "csv" in fmt:
                out.append(
                    {
                        "dataset": name,
                        "id": r["id"],
                        "name": r.get("name") or "",
                        "url": r["url"],
                        "format": fmt,
                        "modified": r.get("last_modified") or r.get("created") or "",
                    }
                )
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    res = resources()
    (out_dir / "resources.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    todo = res if limit is None else res[:limit]
    files = []
    for r in todo:
        ext = "csv" if "csv" in r["format"] else "xlsx"
        base = re.sub(r"[^A-Za-z0-9._-]+", "_", r["url"].rsplit("/", 1)[-1] or r["id"])
        dest = out_dir / r["dataset"] / ("%s_%s.%s" % (r["id"][:8], base.rsplit(".", 1)[0][:60], ext))
        if not dest.exists():
            http.download(r["url"], dest, retries=2)
        files.append(str(dest))
    return {"files": files[:20], "records": len(files), "notes": "%d resource files of %d listed" % (len(files), len(res))}
