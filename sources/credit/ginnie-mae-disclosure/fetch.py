"""Fetch ginnie-mae-disclosure: Ginnie Mae MBS disclosure data (pool- and loan-level), bulk.ginniemae.gov.

The file catalogue is public JSON at https://www.ginniemae.gov/bulk-content/api/disclosure-data (every
file name, category, size and modification time). The files themselves are served by
https://www.ginniemae.gov/disclosure-api/api/download?dlfile=<directoryName>/<fileName> and return
HTTP 401 unless the request carries the logged-in session token (cookie gm_up_token) of a free
Disclosure Data Download account; Ginnie Mae's "Automating File Download Guide" describes this.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: save the public catalogue, then the N smallest files (needs the session token)
  limit=None -> catalogue plus every file in the single-family loan/pool, HMBS, multifamily and factor
                categories, saved as-is (resumable). Needs GINNIE_SESSION_TOKEN.
"""

import json
from pathlib import Path

from ofd import config, http

CATALOG = "https://www.ginniemae.gov/bulk-content/api/disclosure-data"
DOWNLOAD = "https://www.ginniemae.gov/disclosure-api/api/download"


def _size(item):
    try:
        return int(str(item.get("fileSize", "0")).replace(",", ""))
    except ValueError:
        return 0


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    catalog = http.get_json(CATALOG)
    cat_path = out_dir / "catalog.json"
    cat_path.write_text(json.dumps(catalog, indent=1), encoding="utf-8")
    items = [dict(i, category=c) for c, lst in catalog.items() for i in lst if i.get("fileName")]
    token = config.require(
        "GINNIE_SESSION_TOKEN",
        "Register free at https://www.ginniemae.gov/disclosure/download-login, sign in, and copy the value of the gm_up_token cookie.",
    )
    items = sorted(items, key=_size)
    if limit is not None:
        items = [i for i in items if _size(i) > 1000][:limit]
    files = [str(cat_path)]
    headers = {"Cookie": "gm_up_token=%s" % token, "Authorization": "Bearer %s" % token}
    for item in items:
        rel = "%s/%s" % (item.get("directoryName", "data_bulk"), item["fileName"].strip())
        dest = out_dir / item["category"].replace(" ", "_") / item["fileName"].strip()
        if not dest.exists():
            http.download(DOWNLOAD, dest, params={"dlfile": rel}, headers=headers, timeout=900)
        files.append(str(dest))
    return {
        "files": files[:20],
        "records": len(items),
        "notes": "%d catalogue files (%d listed)" % (len(items), sum(len(v) for v in catalog.values())),
    }
