"""Fetch yc-oss-companies: every publicly launched Y Combinator company (name, batch, status, industry,
description, team size, location, website), from the community-maintained static JSON API
https://yc-oss.github.io/api/ , refreshed daily from YC's own search index by a GitHub Action.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N companies (the 11 MB file is read in full; same request as a full run)
  limit=None -> all companies as companies.jsonl, plus meta.json and the latest changes summary
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://yc-oss.github.io/api/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    companies = http.get_json(BASE + "companies/all.json")
    if limit is not None:
        companies = companies[:limit]
    dest = out_dir / "companies.jsonl"
    dest.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in companies), encoding="utf-8")
    files = [str(dest)]
    for name in ("meta.json", "changes/latest.json"):
        try:
            data = http.get_json(BASE + name)
        except http.FetchError:
            continue
        p = out_dir / name.replace("/", "_")
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        files.append(str(p))
    return {"files": files, "records": len(companies), "notes": "yc-oss all.json"}
