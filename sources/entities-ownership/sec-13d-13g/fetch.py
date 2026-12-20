"""Fetch sec-13d-13g: SEC Schedule 13D and 13G beneficial-ownership filings (holders of more than 5% of a class).

EDGAR form types: SC 13D, SC 13D/A, SC 13G, SC 13G/A (1994 to Dec 2024, free-text SGML/HTML documents) and
SCHEDULE 13D, SCHEDULE 13D/A, SCHEDULE 13G, SCHEDULE 13G/A (from 18 Dec 2024, structured XML primary_doc.xml).
Discovery is through EDGAR's form index; each filing is then fetched as the complete submission text file
(edgar/data/<subject CIK>/<accession>.txt), which holds every document of the filing.

  full run   quarterly form.idx files https://www.sec.gov/Archives/edgar/full-index/{yyyy}/QTR{q}/form.idx
             from 1994 Q1, newest first (resumable: a filing already on disk is skipped)
  sample     the daily index https://www.sec.gov/Archives/edgar/daily-index/{yyyy}/QTR{q}/form.{yyyymmdd}.idx,
             walking back from today until N filings were found (same line format, a few hundred KB per day)

sec.gov requires a contact email in the User-Agent: set OFD_CONTACT in .env (ofd.http adds it;
this module never sees or stores it). Respect SEC fair access: at most 10 requests per second (the shared
helper throttles to one request per 0.15 s).

fetch(out_dir, limit=None)
  limit=N    -> sample mode as above; each filing text is cut at 400 KB
  limit=None -> everything
"""

import datetime as dt
import json
import re
from pathlib import Path

from ofd import http
from ofd.kit import edgar

FORM = re.compile(r"^(SC 13[DG](?:/A)?|SCHEDULE 13[DG](?:/A)?)\s+")
FULL = "https://www.sec.gov/Archives/edgar/full-index/%d/QTR%d/form.idx"
DAILY = "https://www.sec.gov/Archives/edgar/daily-index/%d/QTR%d/form.%s.idx"
FILE = "https://www.sec.gov/Archives/%s"
FIRST_YEAR = 1994


def parse_index(text):
    for line in text.splitlines():
        m = FORM.match(line)
        if not m:
            continue
        parts = line.rsplit(None, 3)
        if len(parts) != 4:
            continue
        prefix, cik, date, path = parts
        yield {"form": m.group(1), "company": prefix[len(m.group(0)) :].strip(), "cik": cik, "date_filed": date, "path": path}


def _save(row, out_dir, cap):
    acc = row["path"].rsplit("/", 1)[-1]
    dest = out_dir / "filings" / acc
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    r = http.get(FILE % row["path"], max_bytes=cap) if cap else http.get(FILE % row["path"])
    dest.write_bytes(r.content)
    return dest


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "index.jsonl"
    files, n = [], 0
    with open(meta_path, "a", encoding="utf-8") as meta:
        if limit is not None:
            day = dt.date.today()
            for _ in range(60):
                day -= dt.timedelta(days=1)
                if day.weekday() >= 5:
                    continue
                q = (day.month - 1) // 3 + 1
                try:
                    text = http.get_text(DAILY % (day.year, q, day.strftime("%Y%m%d")))
                except http.FetchError as e:
                    if e.status in (403, 404):  # holiday / not published
                        continue
                    raise
                for row in parse_index(text):
                    meta.write(json.dumps(row) + "\n")
                    files.append(str(_save(row, out_dir, 400_000)))
                    n += 1
                    if n >= limit:
                        break
                if n >= limit:
                    break
        else:
            for y, q in edgar.quarters_newest_first((FIRST_YEAR, 1)):
                try:
                    text = http.get_text(FULL % (y, q))
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
                for row in parse_index(text):
                    meta.write(json.dumps(row) + "\n")
                    _save(row, out_dir, None)
                    n += 1
    files.append(str(meta_path))
    return {"files": files[:25], "records": n, "notes": "%d 13D/13G filings" % n}
