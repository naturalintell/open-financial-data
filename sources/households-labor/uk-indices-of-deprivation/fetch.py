"""Fetch uk-indices-of-deprivation: English Indices of Deprivation (IoD 2010, 2015, 2019, 2025) at LSOA level.

Discovery through the GOV.UK content API (keyless JSON):
  https://www.gov.uk/api/content/government/statistics/english-indices-of-deprivation-<year>
whose details.attachments list every file (statistical release, files 1-15 as xlsx, and the all-in-one csv of ranks,
scores, deciles and population denominators for every LSOA). This fetcher saves the all-in-one csv per vintage plus a
manifest of every attachment (title, url, size) so a later session can pull the xlsx domain/sub-domain/underlying
indicator workbooks if wanted.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest vintage csv cut to its header plus N rows (Range request) and the manifest
  limit=None -> the csv of every vintage in full, resumable (existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

API = "https://www.gov.uk/api/content/government/statistics/english-indices-of-deprivation-%s"
YEARS = ["2025", "2019", "2015", "2010"]
ASSETS = "https://assets.publishing.service.gov.uk"


def _attachments(year):
    d = http.get_json(API % year)
    out = []
    for a in d.get("details", {}).get("attachments", []):
        url = a.get("url") or ""
        if url.startswith("/"):
            continue  # HTML attachment pages
        out.append({"title": a.get("title"), "url": url, "bytes": a.get("file_size"), "type": a.get("content_type")})
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {}
    files, rows = [], 0
    years = YEARS[:1] if limit is not None else YEARS
    for y in YEARS:
        manifest[y] = _attachments(y)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    files.append(str(out_dir / "manifest.json"))
    for y in years:
        csvs = [a for a in manifest[y] if a["url"].lower().endswith(".csv")]
        for a in csvs:
            dest = out_dir / ("iod%s_%s" % (y, a["url"].rsplit("/", 1)[1]))
            if limit is not None:
                raw = http.get(a["url"], max_bytes=max(4000, limit * 700)).content
                lines = raw.decode("utf-8-sig", errors="replace").split("\n")[: limit + 1]
                dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
                rows += len(lines) - 1
            elif not dest.exists():
                http.download(a["url"], dest)
            files.append(str(dest))
    return {"files": files, "records": rows, "notes": "vintages %s" % ", ".join(years)}
