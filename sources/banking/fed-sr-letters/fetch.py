"""Fetch fed-sr-letters: Federal Reserve Supervision and Regulation (SR) Letters.

SR letters are the Board's supervisory guidance to examiners and banks (1990 to present): capital,
risk management, stress testing, model risk (SR 11-7), consumer compliance, etc. The all-years index
links one page per year; each year page links one HTML page per letter (SRYYNN.htm).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N letters
  limit=None -> every letter on every year page, saved as raw HTML (skips existing files)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov"
ALL = BASE + "/supervisionreg/srletters/sr-letters-all-years.htm"
# 2011 onward the year pages link /supervisionreg/srletters/SRYYNN.htm; earlier years link /boarddocs/srletters/YYYY/srYYNN.htm
LETTER = r'href="(/(?:supervisionreg/srletters|boarddocs/srletters/\d{4})/[Ss][Rr]\d{4}[^"/]*\.htm)"'


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    index = http.get_text(ALL)
    years = sorted(set(re.findall(r'href="/supervisionreg/srletters/(\d{4})\.htm"', index)), reverse=True)
    files, n = [], 0
    seen = set()
    for y in years:
        html = http.get_text(BASE + "/supervisionreg/srletters/%s.htm" % y)
        for href in sorted(set(re.findall(LETTER, html)), reverse=True):
            key = href.rsplit("/", 1)[1].lower()
            if key in seen:
                continue
            seen.add(key)
            dest = out_dir / key
            if not dest.exists():
                dest.write_bytes(http.get(BASE + href).content)
            files.append(str(dest))
            n += 1
            if limit is not None and n >= limit:
                return {"files": files, "records": n, "notes": "sample"}
    return {"files": files, "records": n, "notes": "%d year pages" % len(years)}
