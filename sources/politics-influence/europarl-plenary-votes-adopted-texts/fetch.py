"""Fetch europarl-plenary-votes-adopted-texts: European Parliament Open Data Portal API v2.

https://data.europarl.europa.eu/api/v2/ (keyless; Open Data Portal, CC-BY 4.0)
  meetings?year=YYYY                         plenary sittings (id MTG-PL-YYYY-MM-DD) and other meetings
  meetings/{MTG-PL-...}/vote-results         every vote of a plenary sitting: report, amendment, roll-call (RCV) activities
  adopted-texts?year=YYYY                    texts adopted by Parliament (TA-term-year-number) with EuroVoc subjects and links
                                             to docx/pdf/xml manifestations in 24 languages

Layout: meetings/<year>.json, vote_results/<meeting>.json, adopted_texts/<year>.json

fetch(out_dir, limit=None)
  limit=N    -> sample: latest full year, N plenary sittings' vote results and N adopted texts
  limit=None -> years 2004..now for adopted texts / meetings (portal returns empty for years without data),
                every plenary sitting's vote results; resumable per file
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://data.europarl.europa.eu/api/v2/"
FMT = "application/ld+json"
PAGE = 500


def _list(path, params, max_rows=None):
    rows, offset = [], 0
    while True:
        size = PAGE if max_rows is None else min(PAGE, max_rows - len(rows))
        if size <= 0:
            break
        p = {"format": FMT, "limit": size, "offset": offset}
        p.update(params)
        try:
            raw = http.get(API + path, params=p, timeout=180).content
            data = json.loads(raw).get("data", []) if raw.strip() else []
        except http.FetchError as e:
            if e.status not in (204, 404):
                raise  # a transient error must not silently truncate a year or sitting
            data = []
        except ValueError:
            data = []
        rows += data
        if len(data) < size:
            break
        offset += size
    return rows


def _save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    this_year = dt.date.today().year
    years = [this_year - 1] if limit is not None else list(range(this_year, 2003, -1))
    files, total = [], 0
    for y in years:
        mpath = out_dir / "meetings" / ("%d.json" % y)
        if mpath.exists():
            meetings = json.loads(mpath.read_text(encoding="utf-8"))
        else:
            meetings = _list("meetings", {"year": y}, limit)
            if meetings:
                _save(mpath, meetings)
        if meetings:
            files.append(str(mpath))
            total += len(meetings)
        plenary = [m["activity_id"] for m in meetings if str(m.get("activity_id", "")).startswith("MTG-PL-")]
        if limit is not None:
            plenary = plenary[:limit]
        for mid in plenary:
            vpath = out_dir / "vote_results" / (mid + ".json")
            if not vpath.exists():
                votes = _list("meetings/%s/vote-results" % mid, {})
                if not votes:
                    continue
                _save(vpath, votes)
            files.append(str(vpath))
            total += 1
        tpath = out_dir / "adopted_texts" / ("%d.json" % y)
        if not tpath.exists():
            texts = _list("adopted-texts", {"year": y}, limit)
            if texts:
                _save(tpath, texts)
        if tpath.exists():
            files.append(str(tpath))
            total += len(json.loads(tpath.read_text(encoding="utf-8")))
    return {"files": files[:60], "records": total, "notes": "meetings, vote-results per plenary sitting, adopted texts"}
