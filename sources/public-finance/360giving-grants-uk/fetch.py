"""Fetch 360giving-grants-uk: UK charitable and public grant-making published in the 360Giving standard.

The 360Giving Data Registry (https://registry.threesixtygiving.org/data.json, keyless, about 900 entries)
lists one downloadable file per publisher dataset (foundations, trusts, councils, lottery funders,
government departments): downloadURL, licence, publisher and org id. The files sit on each
publisher's own website as CSV, XLSX or JSON, so this fetcher downloads them one by one, politely,
and keeps the original format. (GrantNav, the aggregated search site, offers full JSON/CSV
exports too, but only through its search UI.)

  limit=N    -> sample mode: the first N registry entries whose file is CSV or JSON (keeps xlsx out of
                the token measurement), each capped at 2 MB with HTTP Range where honoured
  limit=None -> every registry entry (resumable: existing files skipped; failures are logged to
                failures.jsonl and skipped, since publisher sites come and go)
"""

import json
import re
from pathlib import Path

from ofd import http

REGISTRY = "https://registry.threesixtygiving.org/data.json"


def _ext(url):
    m = re.search(r"\.(csv|json|xlsx|xls|ods)(?:$|\?)", url.lower())
    return m.group(1) if m else "bin"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "files").mkdir(parents=True, exist_ok=True)
    reg = http.get_json(REGISTRY)
    (out_dir / "registry.json").write_text(json.dumps(reg, ensure_ascii=False))
    items = [(r, d["downloadURL"]) for r in reg for d in (r.get("distribution") or [])[:1] if d.get("downloadURL")]
    if limit is not None:
        items = [(r, u) for r, u in items if _ext(u) in ("csv", "json")][:limit]
    files, fails, nbytes = [str(out_dir / "registry.json")], [], 0
    for r, url in items:
        dest = out_dir / "files" / ("%s.%s" % (r["identifier"], _ext(url)))
        if limit is not None or not dest.exists():
            try:
                info = http.download(url, dest, max_bytes=2 * 1024 * 1024 if limit else None, retries=1, resume=False)
                nbytes += info["bytes"]
            except http.FetchError as e:
                fails.append({"identifier": r["identifier"], "url": url, "error": str(e)[:200]})
                continue
        files.append(str(dest))
    if fails:
        (out_dir / "failures.jsonl").write_text("".join(json.dumps(f) + "\n" for f in fails))
    return {
        "files": files,
        "records": len(files) - 1,
        "notes": "%d of %d registry files fetched, %d failed, %d bytes" % (len(files) - 1, len(items), len(fails), nbytes),
    }
