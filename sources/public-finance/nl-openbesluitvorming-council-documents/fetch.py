"""Fetch nl-openbesluitvorming-council-documents: full text of Dutch municipal, provincial and water-board council documents.

OpenBesluitvorming.nl (Ontola / Open State Foundation lineage; data CC0) indexes 6.5M+ documents from 390+ organisations.
  /api/sources                                  list of source keys (one per organisation)
  /api/export/snapshot?source=K&limit=1000      NDJSON of entity records (cursor in X-Next-Cursor), no text inline
  /api/entities/{entity_id}                     one entity incl. `markdownText` (extracted document text)
The API allows 60 units per minute and one unit per entity, so the fetcher paces itself at about 1 entity a second.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N documents (from the first documents of a few organisations)
  limit=None -> every Document of every source; resumable per source (cursor and finished sources are stored)
"""

import json
import time
import urllib.parse
from pathlib import Path

from ofd import http

BASE = "https://openbesluitvorming.nl/api"
PACE = 1.1  # seconds per entity request: stays inside 60 units per minute


def _get(url, **kw):
    for attempt in range(6):
        try:
            return http.get(url, **kw)
        except http.FetchError as e:
            if e.status in (429, 503) and attempt < 5:
                time.sleep(5 * (attempt + 1))
                continue
            raise


def _state(path):
    return json.loads(path.read_text()) if path.exists() else {"done": [], "cursor": {}}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sources = [s["key"] for s in _get(BASE + "/sources").json()["sources"] if not s.get("isAggregate")]
    if limit:
        sources = sources[40:44]  # a handful of organisations in sample mode
    st_path = out_dir / "state.json"
    st = _state(st_path)
    files, docs = [], 0
    for key in sources:
        if key in st["done"]:
            continue
        dest = out_dir / ("%s.jsonl" % key)
        cursor = st["cursor"].get(key)
        n_src = 0
        with open(dest, "a", encoding="utf-8") as fh:
            while True:
                url = "%s/export/snapshot?source=%s&limit=%d" % (BASE, urllib.parse.quote(key), 50 if limit else 1000)
                if cursor:
                    url += "&cursor=" + urllib.parse.quote(cursor)
                try:
                    r = _get(url)
                except http.FetchError as e:
                    if e.status == 400:  # source without a snapshot yet
                        break
                    raise
                recs = [json.loads(l) for l in r.content.decode("utf-8").split("\n") if l.strip()]
                for rec in recs:
                    if rec.get("entity_type") != "Document" or rec.get("op") == "delete":
                        continue
                    ent = _get("%s/entities/%s" % (BASE, urllib.parse.quote(rec["entity_id"], safe=":"))).json()
                    text = ent.get("markdownText") or ""
                    fh.write(
                        json.dumps(
                            {
                                "entity_id": rec["entity_id"],
                                "organization": ent.get("organization"),
                                "title": ent.get("title"),
                                "date": ent.get("sortDate"),
                                "meeting_id": ent.get("meetingId"),
                                "source_url": ent.get("sourceUrl"),
                                "text": text,
                            },
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                    docs += 1
                    n_src += 1
                    time.sleep(PACE)
                    if limit and docs >= limit:
                        break
                cursor = r.headers.get("x-next-cursor") or cursor
                st["cursor"][key] = cursor
                st_path.write_text(json.dumps(st))
                if (limit and docs >= limit) or (r.headers.get("x-has-more") or "").lower() != "true":
                    break
        files.append(str(dest))
        if limit and docs >= limit:
            break
        st["done"].append(key)
        st_path.write_text(json.dumps(st))
    return {"files": files, "records": docs, "notes": "documents with markdownText; paced at ~1 entity/s (API budget 60 units/min)"}
