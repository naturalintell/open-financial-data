"""Fetch switzerland-shab-amtsblattportal: Swiss Official Gazette of Commerce (SHAB / FOSC) and cantonal gazettes via the
Amtsblattportal open API (no key).

  List    https://amtsblattportal.ch/api/v1/publications/xml?publicationStates=PUBLISHED&tenant=shab&publicationDate.start=D&publicationDate.end=D
          &pageRequest.page=P&pageRequest.size=1000   -> <publication ref=".../publications/<uuid>/xml"> items (metadata only, no text)
  Detail  https://amtsblattportal.ch/api/v1/publications/<uuid>/xml   -> full notice XML with <content><publicationText> and structured
          company / purpose / persons blocks (rubric HR commercial register, KK debt enforcement and bankruptcy, SB, AB, AW ...)

The search offset is capped at 10,000 per query, so the listing runs one publication day at a time (about 1,200 notices a
day at most). Data starts in 2018.

Output: shab/<YYYY-MM-DD>/<uuid>.xml (the detail document).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest notices (detail XML), walking back day by day
  limit=None -> every day from today back to 2018-01-01 (resumable: existing files are skipped; ~2.8 million detail requests)
"""

import datetime as dt
import re
from pathlib import Path

from ofd import http

API = "https://amtsblattportal.ch/api/v1/publications"
START = dt.date(2018, 1, 1)


def _day_refs(day):
    refs, page = [], 0
    while True:
        xml = http.get_text(
            API + "/xml",
            params={
                "publicationStates": "PUBLISHED",
                "tenant": "shab",
                "publicationDate.start": day.isoformat(),
                "publicationDate.end": day.isoformat(),
                "pageRequest.page": page,
                "pageRequest.size": 1000,
            },
            timeout=180,
        )
        found = re.findall(r'<publication ref="([^"]+)"', xml)
        refs += found
        total = int((re.search(r"<total>(\d+)</total>", xml) or [0, 0])[1])
        if not found or len(refs) >= total:
            return refs
        page += 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, n, nbytes = [], 0, 0
    day = dt.date.today()
    while day >= START and (limit is None or n < limit):
        refs = _day_refs(day)
        for ref in refs:
            if limit is not None and n >= limit:
                break
            uid = ref.rstrip("/").split("/")[-2]
            dest = out_dir / "shab" / day.isoformat() / (uid + ".xml")
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                http.download(ref, dest)
            n += 1
            nbytes += dest.stat().st_size
            if len(files) < 20:
                files.append(str(dest))
        day -= dt.timedelta(days=1)
    return {"files": files, "records": n, "notes": "%d notice XML documents, %.2f MB" % (n, nbytes / 1e6)}
