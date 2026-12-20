"""Fetch ato-smsf-statistics: ATO self-managed super fund (SMSF) quarterly statistical reports and annual overviews.

The ATO publishes these on data.gov.au (CKAN). Resource list comes from
  https://data.gov.au/data/api/3/action/package_show?id=self-managed-superannuation-funds
Every resource (xlsx quarterly reports, annual overview tables, PDF infographics) is downloaded raw.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N resources (newest first), files over 8 MB skipped
  limit=None -> every resource (resumable: existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

PKG = "https://data.gov.au/data/api/3/action/package_show?id=self-managed-superannuation-funds"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    res = http.get_json(PKG)["result"]["resources"]
    files, n = [], 0
    (out_dir / "resources.json").write_text(
        "\n".join(__import__("json").dumps({k: r.get(k) for k in ("name", "format", "url", "size", "last_modified")}) for r in res)
    )
    for r in res:
        if limit is not None and n >= limit:
            break
        url = r.get("url") or ""
        if not url:
            continue
        name = re.sub(r"[^A-Za-z0-9._-]", "_", url.rsplit("/", 1)[-1])
        dest = out_dir / name
        if not dest.exists():
            if limit is not None and (r.get("size") or 0) > 8 << 20:
                continue
            http.download(url, dest, timeout=300)
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "%d of %d CKAN resources" % (n, len(res))}
