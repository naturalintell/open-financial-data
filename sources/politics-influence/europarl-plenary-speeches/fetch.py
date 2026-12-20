"""Fetch europarl-plenary-speeches: every plenary debate speech of the European Parliament, with English text.

European Parliament Open Data Portal API v2 (no key):
  GET https://data.europarl.europa.eu/api/v2/speeches?sitting-date=YYYY-MM-DD&sitting-date-end=YYYY-MM-DD
        &language=en&include-output=xml_fragment&format=application/ld+json&limit=100&offset=N
Each record is one speech: sitting date, agenda item label, speaker (person id, joins to the MEP records), original language,
verbatim-report subdivision id (CRE-9-...), and with include-output=xml_fragment the speech text as XML (the API
translates into English when language=en). Coverage in the API starts around mid-2021; HTTP 204 means no speeches.

Output: speeches/YYYY-MM.jsonl (one speech per line, reduced to the English label and English text).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N speeches of the newest month that has any
  limit=None -> every month from the current one back to START (resumable: complete months are skipped)
"""

import calendar
import datetime as dt
import json
from pathlib import Path

from ofd import http

URL = "https://data.europarl.europa.eu/api/v2/speeches"
START = (2021, 6)
PAGE = 100


def _months():
    t = dt.date.today()
    y, m = t.year, t.month
    while (y, m) >= START:
        yield y, m
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)


def _slim(x):
    rec = (x.get("recorded_in_a_realization_of") or [{}])[0]
    frag = rec.get("api:xmlFragment") or {}
    part = x.get("had_participation") or {}
    return {
        "id": x.get("id"),
        "activity_id": x.get("activity_id"),
        "date": x.get("activity_date"),
        "start": x.get("activity_start_date"),
        "end": x.get("activity_end_date"),
        "type": x.get("had_activity_type"),
        "label_en": (x.get("activity_label") or {}).get("en"),
        "speaker_person": part.get("had_participant_person"),
        "speaker_role": part.get("participation_role"),
        "verbatim_id": rec.get("identifier"),
        "agenda_item": rec.get("is_part_of"),
        "original_language": rec.get("originalLanguage"),
        "text_en_xml": frag.get("en"),
    }


def _page(first, last, offset):
    r = http.request(
        URL,
        params={
            "sitting-date": first,
            "sitting-date-end": last,
            "language": "en",
            "include-output": "xml_fragment",
            "format": "application/ld+json",
            "limit": PAGE,
            "offset": offset,
        },
        timeout=180,
    )
    if r.status == 204 or not r.content:
        return []
    return r.json().get("data") or []


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir) / "speeches"
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for y, m in _months():
        name = "%04d-%02d.jsonl" % (y, m)
        dest = out_dir / name
        first = "%04d-%02d-01" % (y, m)
        last = "%04d-%02d-%02d" % (y, m, calendar.monthrange(y, m)[1])
        cur_month = (y, m) == (dt.date.today().year, dt.date.today().month)
        if dest.exists() and not cur_month and limit is None:
            files.append(str(dest))
            continue
        rows, offset = [], 0
        while True:
            data = _page(first, last, offset)
            rows.extend(_slim(x) for x in data)
            offset += PAGE
            if len(data) < PAGE or (limit is not None and len(rows) >= limit - n):
                break
        if limit is not None:
            rows = rows[: limit - n]
        if rows:
            dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
            files.append(str(dest))
            n += len(rows)
        if limit is not None and n >= limit:
            break
    return {"files": files[:20], "records": n, "notes": "%d speeches" % n}
