"""Fetch world-bank-indicator-catalogue: the World Bank Indicators API metadata catalogue.

One record = one indicator definition (id, name, unit, source database, topic, long methodology note and
source organisation) for any of the ~29,500 indicators across the 71 World Bank data sources (WDI, Global
Financial Development, Findex, Doing Business, Worldwide Governance, IDS, Statistical Capacity, Gender,
Africa Development Indicators, ...). Also saves the lists of sources and topics. The series values themselves
come from https://api.worldbank.org/v2/country/all/indicator/<id>?format=json&per_page=20000.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N indicators (one small page)
  limit=None -> every indicator (30 pages of 1000), plus sources and topics
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://api.worldbank.org/v2"


def _dump(path, rows):
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    sources = http.get_json(BASE + "/sources", params={"format": "json", "per_page": 500})[1]
    topics = http.get_json(BASE + "/topic", params={"format": "json", "per_page": 100})[1]
    _dump(out_dir / "sources.jsonl", sources)
    _dump(out_dir / "topics.jsonl", topics)
    files += [str(out_dir / "sources.jsonl"), str(out_dir / "topics.jsonl")]
    out = out_dir / "indicators.jsonl"
    n, page, total = 0, 1, None
    per = 1000 if limit is None else min(1000, limit)
    with open(out, "w", encoding="utf-8") as fh:
        while True:
            meta, rows = http.get_json(BASE + "/indicator", params={"format": "json", "per_page": per, "page": page})
            total = meta.get("total")
            for r in rows or []:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
            if not rows or n >= (limit or total) or page >= meta.get("pages", 1):
                break
            page += 1
    files.append(str(out))
    return {"files": files, "records": n, "notes": "indicators in API: %s; sources: %d; topics: %d" % (total, len(sources), len(topics))}
