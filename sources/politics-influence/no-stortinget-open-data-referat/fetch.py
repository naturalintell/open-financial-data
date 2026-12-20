"""Fetch no-stortinget-open-data-referat: verbatim reports (referat) of the Norwegian Storting from its open data API.

Official open data service of the Storting (no key):
  GET https://data.stortinget.no/eksport/sesjoner                                              list of sessions (1990-91 ...)
  GET https://data.stortinget.no/eksport/publikasjoner?publikasjontype=referat&sesjonid=2021-2022   publications of a session
  GET https://data.stortinget.no/eksport/publikasjon?publikasjonid=refs-202122-06-17             XML of one report
Ids: refs-* = plenary sittings (Stortingsmote), refe-* = committee hearings and the EEA committee, refh-* = open hearings.

Output: xml/{session}/{publication id}.xml and index.jsonl.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N publications of the latest complete session (2024-2025)
  limit=None -> every session from 1993-94 on (about 6,000 publications), resumable (existing files skipped)
"""

import json
import re
import time
from pathlib import Path

from ofd import http

BASE = "https://data.stortinget.no/eksport/"
PACE = 0.7  # seconds between downloads: the service allows 100 API calls per minute (data.stortinget.no/om-datatjenesten/bruksvilkar/), above that it answers 429


def _sessions():
    xml = http.get_text(BASE + "sesjoner")
    ids = re.findall(r"<id>(\d{4}-\d{2,4})</id>", xml)
    out = []
    for s in ids:
        if s not in out:
            out.append(s)
    return out


def _pubs(session):
    time.sleep(PACE)
    xml = http.get_text(BASE + "publikasjoner", params={"publikasjontype": "referat", "sesjonid": session})
    pubs = []
    for m in re.finditer(r"<publikasjon>.*?</publikasjon>", xml, re.S):
        b = m.group(0)
        pid = re.search(r"<id>([^<]+)</id>", b)
        title = re.search(r"<tittel>([^<]*)</tittel>", b)
        date = re.search(r"<dato>([^<]*)</dato>", b)
        if pid:
            pubs.append({"id": pid.group(1), "title": title.group(1) if title else "", "date": date.group(1)[:10] if date else ""})
    pubs.sort(key=lambda x: (not x["id"].startswith("refs"), x["date"]))  # plenary sittings first
    return pubs


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    sessions = ["2024-2025"] if limit is not None else [s for s in _sessions() if s <= "2026-2027" and s >= "1993-94"]
    files, n, nbytes = [], 0, 0
    (out_dir).mkdir(parents=True, exist_ok=True)
    idx = open(out_dir / "index.jsonl", "a", encoding="utf-8")
    for s in sessions:
        for p in _pubs(s):
            dest = out_dir / "xml" / s / (p["id"] + ".xml")
            if not (dest.exists() and dest.stat().st_size > 0):
                r = http.download(BASE + "publikasjon", dest, params={"publikasjonid": p["id"]}, timeout=180)
                nbytes += r["bytes"]
                time.sleep(PACE)
            idx.write(json.dumps(dict(p, session=s), ensure_ascii=False) + "\n")
            files.append(str(dest))
            n += 1
            if limit is not None and n >= limit:
                idx.close()
                return {"files": files, "records": n, "notes": "%d reports, %.1f MB" % (n, nbytes / 1e6)}
    idx.close()
    return {"files": files[:20], "records": n, "notes": "%d reports, %.1f MB downloaded" % (n, nbytes / 1e6)}
