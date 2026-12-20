"""Fetch ireland-oireachtas-api: Houses of the Oireachtas (Ireland) open data API.

API https://api.oireachtas.ie/v1/ (keyless, CC-BY). Endpoints used:
  legislation   every bill (6,000+) with sponsors, stages/events, acts, amendment lists
  members       every TD/Senator with memberships, parties, constituencies
  debates       debate records per sitting (chamber and committee) with sections, speakers and a link to full Akoma Ntoso XML
  divisions     recorded votes with the names of members voting Ta / Nil
  questions     parliamentary questions with asker, minister and question text
Plus the full-text debate XML (formats.xml.uri) for each debate record.

Layout: legislation/page-*.json, members/page-*.json, debates/<year>.jsonl, divisions/<year>.jsonl,
        questions/<year>-<MM>.jsonl, debate_xml/<chamber>-<date>-<name>.xml

fetch(out_dir, limit=None)
  limit=N   -> sample: N bills, N members, N debates (with their XML), N divisions, N questions from the latest full year
  limit=None-> everything, year windows 1919..now, resumable (existing files skipped)
"""

import datetime as dt
import json
import re
from pathlib import Path

from ofd import http

API = "https://api.oireachtas.ie/v1/"
PAGE = 200
FIRST_YEAR = 1919


def _page_all(endpoint, params, max_rows=None):
    rows, skip = [], 0
    while True:
        size = PAGE if max_rows is None else min(PAGE, max_rows - len(rows))
        if size <= 0:
            break
        p = dict(params)
        p.update({"limit": size, "skip": skip})
        data = http.get_json(API + endpoint, params=p)
        res = data.get("results") or []
        rows += res
        if len(res) < size:
            break
        skip += size
    return rows


def _write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def _debate_xml(rows, out_dir, max_n):
    n, files = 0, []
    for r in rows:
        uri = (((r.get("debateRecord") or {}).get("formats") or {}).get("xml") or {}).get("uri")
        if not uri:
            continue
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", uri.split("debateRecord/")[-1])
        dest = out_dir / "debate_xml" / name
        if not dest.exists():
            try:
                raw = http.get(uri).content
            except http.FetchError:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(raw)
        files.append(str(dest))
        n += 1
        if max_n is not None and n >= max_n:
            break
    return files


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    year = dt.date.today().year
    if limit is not None:
        y = year - 1
        win = {"date_start": "%d-01-01" % y, "date_end": "%d-12-31" % y}
        for ep in ("legislation", "members"):
            rows = _page_all(ep, {}, limit)
            _write_jsonl(out_dir / ep / "sample.jsonl", rows)
            files.append(str(out_dir / ep / "sample.jsonl"))
            total += len(rows)
        for ep in ("debates", "divisions", "questions"):
            rows = _page_all(ep, win, limit)
            _write_jsonl(out_dir / ep / ("%d.jsonl" % y), rows)
            files.append(str(out_dir / ep / ("%d.jsonl" % y)))
            total += len(rows)
            if ep == "debates":
                files += _debate_xml(rows, out_dir, min(limit, 5))
        return {"files": files, "records": total, "notes": "sample from %d" % y}
    for ep in ("legislation", "members"):
        dest = out_dir / ep / "all.jsonl"
        if not dest.exists():
            rows = _page_all(ep, {})
            _write_jsonl(dest, rows)
            total += len(rows)
        files.append(str(dest))
    for y in range(year, FIRST_YEAR - 1, -1):
        for ep in ("debates", "divisions"):
            dest = out_dir / ep / ("%d.jsonl" % y)
            if not dest.exists():
                rows = _page_all(ep, {"date_start": "%d-01-01" % y, "date_end": "%d-12-31" % y})
                _write_jsonl(dest, rows)
            else:
                rows = [json.loads(l) for l in dest.read_text(encoding="utf-8").splitlines()]
            total += len(rows)
            files.append(str(dest))
            if ep == "debates":
                _debate_xml(rows, out_dir, None)
        for m in range(1, 13):  # questions exceed the 10,000 cap per year, so go by month
            start = dt.date(y, m, 1)
            end = dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)
            dest = out_dir / "questions" / ("%d-%02d.jsonl" % (y, m))
            if dest.exists():
                continue
            rows = _page_all("questions", {"date_start": start.isoformat(), "date_end": end.isoformat()})
            _write_jsonl(dest, rows)
            total += len(rows)
    return {"files": files[:50], "records": total, "notes": "full crawl"}
