"""Fetch federal-register-agencies: the Federal Register agency directory (API v1).

One JSON list of every agency that publishes in the Federal Register: id, slug, name, short_name,
parent_id, child_ids, description, url, recent_articles_url. Agencies carry the slug used in
documents.json filters, so this is the lookup between a rule and the regulator behind it.

fetch(out_dir, limit=None)
  limit is ignored (the whole dataset is under 1 MB)
"""

import json
from pathlib import Path

from ofd import http


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = http.get_json("https://www.federalregister.gov/api/v1/agencies.json")
    dest = out_dir / "agencies.jsonl"
    with dest.open("w", encoding="utf-8") as f:
        for a in data:
            f.write(json.dumps(a, ensure_ascii=False) + "\n")
    return {"files": [str(dest)], "records": len(data), "notes": "%d agencies" % len(data)}
