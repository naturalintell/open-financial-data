"""Fetch canada-legisinfo-bills: LEGISinfo (Parliament of Canada) bills, one JSON file per parliamentary session.

https://www.parl.ca/legisinfo/en/bills/json?parlsession=<parl>-<session>   e.g. 44-1 (2 MB); parlsession=all is a single 36 MB file.
Each bill record carries number code (C-5, S-3), long/short titles in EN/FR, sponsor, status, every bill stage with
dates, publications (first reading text, amended text, royal assent), House/Senate vote details, legislative summary
and royal assent / statute chapter.

fetch(out_dir, limit=None)
  limit=N    -> sample: the N newest sessions
  limit=None -> every session from the 35th Parliament (1994) to now, resumable (existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

URL = "https://www.parl.ca/legisinfo/en/bills/json"
# (parliament, number of sessions) from the 35th Parliament (1994) onward; session numbers are probed until empty
FIRST_PARLIAMENT = 35


def _sessions():
    """All (parliament, session) pairs that exist, newest first, discovered by probing."""
    pairs = []
    parl = FIRST_PARLIAMENT
    empty = 0
    while empty < 2:  # stop only after two consecutive empty parliaments, so one transient error does not end the crawl
        found = False
        for sess in (1, 2, 3):
            try:
                data = http.get_json(URL, params={"parlsession": "%d-%d" % (parl, sess)})
            except http.FetchError:
                data = []
            if data:
                pairs.append((parl, sess))
                found = True
        empty = 0 if found else empty + 1
        parl += 1
    return sorted(pairs, reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        pairs = _sessions()
    else:
        pairs = [(45, 1), (44, 1), (44, 2), (43, 1), (43, 2)][:limit]
    files, total = [], 0
    for parl, sess in pairs:
        dest = out_dir / ("bills-%d-%d.json" % (parl, sess))
        if not dest.exists():
            data = http.get_json(URL, params={"parlsession": "%d-%d" % (parl, sess)}, timeout=180)
            if not data:
                continue
            dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        n = len(json.loads(dest.read_text(encoding="utf-8")))
        total += n
        files.append(str(dest))
    return {"files": files, "records": total, "notes": "bills per parliamentary session"}
