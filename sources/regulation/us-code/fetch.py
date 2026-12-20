"""Fetch us-code: the United States Code in USLM XML from the Office of the Law Revision Counsel.

Reads the OLRC download page to find the current release point, then downloads one zip per title:
  https://uscode.house.gov/download/releasepoints/us/pl/{congress}/{law}/xml_usc{NN}@{congress}-{law}.zip
(law is a public-law number, or a string such as 162not155)
(Title files are the same content as xml_uscAll@... but resumable and sample-able.)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N titles, finance titles first (12 Banks, 15 Commerce/Securities, 26 IRC, 31 Money, 11 Bankruptcy ...)
  limit=None -> every title in the current release point (resumable: existing zips are skipped)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://uscode.house.gov/download.html"
BASE = "https://uscode.house.gov/"
PRIORITY = ["12", "15", "26", "31", "11", "07", "42", "05", "18"]
LINK = re.compile(r'href="(download/releasepoints/us/pl/(\d+)/(\w+)/xml_usc(\w+)@\2-\3\.zip)"')


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    found = {}
    for href, cong, law, title in LINK.findall(html):
        if title != "All":
            found[title] = (href, "%s-%s" % (cong, law))
    if not found:
        raise RuntimeError("no xml_usc*.zip links on %s: the page layout changed" % PAGE)
    rank = {t: i for i, t in enumerate(PRIORITY)}
    order = sorted(found, key=lambda t: (rank.get(t, 99), t))
    if limit is not None:
        order = order[:limit]
    files, nbytes = [], 0
    for t in order:
        href, rp = found[t]
        dest = out_dir / ("xml_usc%s@%s.zip" % (t, rp))
        if not dest.exists():
            http.download(BASE + href, dest)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {
        "files": files[:20],
        "records": len(order),
        "notes": "%d title zips, %.1f MB compressed, release point %s" % (len(order), nbytes / 1e6, found[order[0]][1]),
    }
