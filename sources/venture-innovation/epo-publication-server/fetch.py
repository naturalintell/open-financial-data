"""Fetch epo-publication-server: full-text XML of every European patent application (A documents) and
granted patent (B documents) published by the EPO since December 1978, from the European Publication
Server REST API (keyless): https://data.epo.org/publication-server/rest/v1.2/

  publication-dates                      list of ~2,440 weekly publication dates
  publication-dates/<YYYYMMDD>/patents   patents published that day (HTML list of links)
  patents/<EPnnnnnnnNWA1>/document.xml   one document (also .pdf, .html, .zip)

Fair use (EPO charter): 10 GB per IP in any sliding 7-day window. The full run keeps a byte log in
_downloads.json and stops cleanly when it would exceed BUDGET_BYTES in the last 7 days; run it again later.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest publication date, first N documents (one request each)
  limit=None -> all dates newest first, one JSONL per date (doc id + raw XML), resumable by date file
"""

import json
import re
import time
from pathlib import Path

from ofd import http

BASE = "https://data.epo.org/publication-server/rest/v1.2/"
BUDGET_BYTES = 9 * 10**9  # stay under the 10 GB / 7 days fair-use limit
WINDOW = 7 * 24 * 3600


def _dates():
    html = http.get_text(BASE + "publication-dates")
    return sorted(set(re.findall(r"publication-dates/(\d{8})/patents", html)), reverse=True)


def _patents(date):
    html = http.get_text(BASE + "publication-dates/%s/patents" % date)
    return sorted(set(re.findall(r"patents/([A-Z0-9]+)\"", html)))


def _used(log):
    cutoff = time.time() - WINDOW
    return sum(b for t, b in log if t >= cutoff)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log_file = out_dir / "_downloads.json"
    log = json.loads(log_file.read_text()) if log_file.exists() else []
    files, n = [], 0
    for date in _dates():
        dest = out_dir / ("%s.jsonl" % date)
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        ids = _patents(date)
        if limit is not None:
            ids = ids[: max(0, limit - n)]
        rows, stop = [], False
        for pid in ids:
            if _used(log) > BUDGET_BYTES:
                stop = True
                break
            xml = http.get(BASE + "patents/%s/document.xml" % pid).content
            log.append((time.time(), len(xml)))
            rows.append(json.dumps({"doc": pid, "date": date, "xml": xml.decode("utf-8", errors="replace")}, ensure_ascii=False))
        if stop:
            log_file.write_text(json.dumps(log))
            return {"files": files[:20], "records": n, "notes": "paused at the fair-use budget while on %s; rerun later" % date}
        if rows:
            dest.write_text("\n".join(rows) + "\n", encoding="utf-8")
            files.append(str(dest))
            n += len(rows)
        if limit is not None and n >= limit:
            break
    log_file.write_text(json.dumps(log))
    return {"files": files[:20], "records": n, "notes": "%d date file(s)" % len(files)}
