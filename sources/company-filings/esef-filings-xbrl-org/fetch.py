"""Fetch esef-filings-xbrl-org: the filings.xbrl.org ESEF / UKSEF / UKEU repository (XBRL International).

JSON:API index at https://filings.xbrl.org/api/filings (about 27,800 filings from ~8,000 listed issuers, with
validation counts); each filing links the Inline XBRL report (.xhtml), a package zip (whole report package, avg ~16 MB),
an xBRL-JSON file, and the viewer.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: metadata + the .xhtml report for the N most recently added filings
  limit=None -> all filing metadata pages (filings.jsonl, resumable by page) and every .xhtml report
                (resumable: existing files are skipped)
"""

import json
from pathlib import Path

from ofd import http

HOST = "https://filings.xbrl.org"
PAGE = 100


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "packages").mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "filings.jsonl"
    files, seen, page = [], 0, 1
    with open(meta_path, "w", encoding="utf-8") as meta:  # metadata is cheap: rewritten each run, report downloads are resumable
        while limit is None or seen < limit:
            size = PAGE if limit is None else min(PAGE, limit - seen)
            d = http.get_json(
                HOST + "/api/filings", params={"include": "entity", "sort": "-date_added", "page[size]": size, "page[number]": page}
            )
            ents = {e["id"]: e["attributes"] for e in d.get("included", [])}
            rows = d.get("data") or []
            if not rows:
                break
            for r in rows:
                a = r["attributes"]
                ent = ents.get(((r.get("relationships") or {}).get("entity") or {}).get("data", {}).get("id"), {})
                meta.write(json.dumps({"id": r["id"], "entity": ent, **a}, ensure_ascii=False) + "\n")
                url = a.get("report_url") or a.get("package_url")  # the .xhtml report; packages average 16 MB (images, PDFs)
                if url:
                    dest = out_dir / "packages" / (r["id"] + "_" + url.rsplit("/", 1)[-1])
                    if not dest.exists():
                        http.download(HOST + url, dest)
                    files.append(str(dest))
                seen += 1
                if limit is not None and seen >= limit:
                    break
            page += 1
            if len(rows) < size:
                break
    return {"files": [str(meta_path)] + files[:19], "records": seen, "notes": "%d filings with packages" % seen}
