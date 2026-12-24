"""Fetch de-abgeordnetenwatch-api: German politicians, mandates, paid side jobs, committee seats and roll-call votes.

API: https://www.abgeordnetenwatch.de/api/v2/<entity>  (keyless, CC0, 30 requests/minute/IP, at most 1 per second).
Each entity is paged with page & pager_limit (max 1000) and written as one JSONL file per entity.

fetch(out_dir, limit=None)
  limit=N    -> first N rows of every entity (one request each)
  limit=None -> every row of every entity, resumable: a finished entity file (with .done marker) is skipped
"""

import json
import time
from pathlib import Path

from ofd import http

BASE = "https://www.abgeordnetenwatch.de/api/v2/"
ENTITIES = [
    "parliaments",
    "parliament-periods",
    "parties",
    "fractions",
    "politicians",
    "candidacies-mandates",
    "sidejob-organizations",
    "sidejobs",
    "committees",
    "committee-memberships",
    "topics",
    "polls",
    "votes",
]
PAUSE = 2.1  # published limit is 30 requests/minute


def _page(entity, page, size, extra=None):
    params = {"page": page, "pager_limit": size}
    params.update(extra or {})
    for attempt in range(4):
        try:
            return http.get_json(BASE + entity, params=params, timeout=120)
        except http.FetchError as e:
            if e.status == 429:
                time.sleep(65)
                continue
            raise
    raise http.FetchError("rate limited too long for " + entity, 429, BASE + entity)


def _filters(entity, out_dir, limit):
    """Query filters to page an entity under. The unfiltered candidacies-mandates listing holds only current
    mandates, so the full run pages it once per parliament period (from parliament-periods.jsonl, fetched first)."""
    periods = out_dir / "parliament-periods.jsonl"
    if entity != "candidacies-mandates" or limit is not None or not periods.exists():
        return [None]
    ids = [json.loads(line)["id"] for line in open(periods, encoding="utf-8") if line.strip()]
    return [{"parliament_period": i} for i in ids]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    size = min(limit, 1000) if limit else 1000
    files, total = [], 0
    for ent in ENTITIES:
        path = out_dir / (ent + ".jsonl")
        done = out_dir / (ent + ".done")
        if limit is None and done.exists():
            files.append(str(path))
            continue
        n = 0
        with open(path, "w", encoding="utf-8") as fh:
            for extra in _filters(ent, out_dir, limit):
                page = 0
                while True:
                    d = _page(ent, page, size, extra)
                    rows = d.get("data") or []
                    for r in rows:
                        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                    n += len(rows)
                    res = d["meta"]["result"]
                    if limit is not None or not rows or (page + 1) * size >= int(res["total"]):
                        break
                    page += 1
                    time.sleep(PAUSE)
                if limit is not None:
                    break
                time.sleep(PAUSE)
        if limit is None:
            done.write_text("ok")
        time.sleep(PAUSE)
        files.append(str(path))
        total += n
    return {"files": files, "records": total, "notes": "%d entities, %d rows" % (len(ENTITIES), total)}
