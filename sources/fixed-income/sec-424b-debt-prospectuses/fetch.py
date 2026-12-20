"""Fetch sec-424b-debt-prospectuses: SEC EDGAR final prospectuses, pricing supplements and free writing prospectuses.

Form types 424B1-424B8 (prospectus and pricing supplements filed under Rule 424(b)) and FWP (free writing
prospectus). In practice these carry the terms of nearly every US registered debt offering: structured notes
(JPMorgan, Goldman, Morgan Stanley, Citi, BofA, Barclays, HSBC pricing supplements), MTN takedowns, corporate
and agency bond prospectus supplements, ABS and MBS offerings. Equity offerings are in the same forms, so a
later stage filters by issuer SIC code or text.

Method: EDGAR daily form indexes (https://www.sec.gov/Archives/edgar/daily-index/YYYY/QTRn/form.YYYYMMDD.idx),
newest day first, then each matching filing's complete submission text file
(https://www.sec.gov/Archives/edgar/data/<cik>/<accession>.txt, via the index's File Name column).
SEC requires a contact address in the User-Agent: the shared http helper builds it from OFD_CONTACT in .env and
raises NeedsSetup if it is missing. This fetcher could therefore NOT be live-tested on the machine that built it;
URL patterns and the fixed-width index layout follow SEC documentation (sec.gov/Archives/edgar/daily-index/).

fetch(out_dir, limit=None)
  limit=N    -> sample: the N newest matching filings
  limit=None -> every matching filing from 2001-01-01 (resumable: existing files are skipped, one index
                file per day is cached under index/)
"""

import datetime as dt
import re
from pathlib import Path

from ofd import config, http

FORMS = {"424B1", "424B2", "424B3", "424B4", "424B5", "424B7", "424B8", "FWP"}
START = dt.date(2001, 1, 1)
DAILY = "https://www.sec.gov/Archives/edgar/daily-index/%d/QTR%d/form.%s.idx"
ARCHIVES = "https://www.sec.gov/Archives/"
ROW = re.compile(r"^(\S+)\s+(.+?)\s+(\d+)\s+(\d{8})\s+(edgar/\S+)\s*$")  # tolerant of long names that leave one space


def _contact_check():
    config.require("OFD_CONTACT", "SEC hosts need a contact email in the User-Agent. Add OFD_CONTACT=you@example.com to .env.")


def _day_index(day, out_dir):
    cache = out_dir / "index" / ("form.%s.idx" % day.strftime("%Y%m%d"))
    if cache.exists():
        return cache.read_text(encoding="utf-8", errors="replace")
    try:
        text = http.get_text(DAILY % (day.year, (day.month - 1) // 3 + 1, day.strftime("%Y%m%d")))
    except http.FetchError as e:
        if e.status in (403, 404):  # weekend, holiday or day with no index
            return ""
        raise
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(text, encoding="utf-8")
    return text


def fetch(out_dir, limit=None):
    _contact_check()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    day = dt.date.today()
    files, n = [], 0
    while day >= START and (limit is None or n < limit):
        if day.weekday() < 5:
            for line in _day_index(day, out_dir).splitlines():
                m = ROW.match(line)
                if not m or m.group(1) not in FORMS:
                    continue
                form, company, cik, filed, path = m.groups()
                dest = out_dir / form / filed[:4] / (path.rsplit("/", 1)[-1])
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    http.download(ARCHIVES + path, dest, retries=2)
                files.append(str(dest))
                n += 1
                if limit is not None and n >= limit:
                    break
        day -= dt.timedelta(days=1)
    return {"files": files[:50], "records": n, "notes": "%d filings downloaded" % n}
