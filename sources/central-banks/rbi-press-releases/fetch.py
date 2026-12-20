"""Fetch rbi-press-releases: Reserve Bank of India press releases, 1998-present (English).

Each press release is addressable by a sequential id:
  https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=<N>      (about 1 .. 64,200)
The display page without an id lists the newest ids; the largest 'prid=' found there is the upper bound. Pages are ASP.NET
HTML (about 110 KB each, mostly navigation); the title, date, body text and PDF link are extracted.
Covers monetary policy statements, enforcement notices (monetary penalties on banks and NBFCs), licence cancellations,
auction results, regulatory announcements.

fetch(out_dir, limit=None)
  limit=N    -> newest N press releases
  limit=None -> every prid from 1 to the maximum, appended to press_releases.jsonl, resumable (ids already present skipped)
"""

import html as htmlmod
import json
import re
from pathlib import Path

from ofd import http

URL = "https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx"
DATE = re.compile(r"Date\s*:\s*([A-Za-z]{3} \d{1,2}, \d{4})")


def _max_id():
    page = http.get_text(URL)
    ids = [int(x) for x in re.findall(r"prid=(\d+)", page)]
    return max(ids)


def _parse(prid, page):
    a = page.find('class="tableheader"')
    if a < 0:
        return None
    body = re.sub(r"<script.*?</script>|<style.*?</style>", "", page[a:], flags=re.S)
    body = re.sub(r"</(tr|p|div|li|h\d)>|<br\s*/?>", "\n", body)
    body = re.sub(r"<[^>]+>", " ", body)
    body = re.sub(r"[ \t\r\xa0]+", " ", htmlmod.unescape(body))
    body = re.sub(r"\n\s*", "\n", body)
    cut = body.find("Back to previous page")
    if cut > 0:
        body = body[:cut]
    body = body.replace('class="tableheader">', "").strip()
    # drop the archive navigation (year / "All Months" / month list) that follows the release on every page
    body = re.split(r"\n\s*\d{4}\s*\n\s*All Months", body)[0].strip()
    m = DATE.search(body)
    pdf = re.search(r"href='(https://rbidocs\.rbi\.org\.in/[^']+\.PDF)'", page, re.I)
    lines = [l.strip() for l in body.split("\n") if l.strip()]
    title = None
    if m:
        for i, l in enumerate(lines):
            if DATE.search(l) and i + 1 < len(lines):
                title = lines[i + 1]
                break
    return {"prid": prid, "date": m.group(1) if m else None, "title": title, "pdf": pdf.group(1) if pdf else None, "text": body}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "press_releases.jsonl"
    top = _max_id()
    done = set()
    if limit is None and out.exists():
        for line in open(out, encoding="utf-8"):
            try:
                done.add(json.loads(line)["prid"])
            except Exception:
                pass
    ids = range(top, 0, -1) if limit is not None else range(1, top + 1)
    n = 0
    with open(out, "w" if limit is not None else "a", encoding="utf-8") as fh:
        for prid in ids:
            if prid in done:
                continue
            try:
                page = http.get_text("%s?prid=%d" % (URL, prid), max_bytes=1_500_000)
            except http.FetchError as e:
                if e.status in (404, 410, 500):
                    continue
                raise
            rec = _parse(prid, page)
            if not rec or not rec["date"]:
                continue
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
            if limit is not None and n >= limit:
                break
    return {"files": [str(out)], "records": n, "notes": "max prid %d" % top}
