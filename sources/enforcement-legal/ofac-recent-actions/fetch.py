"""Fetch ofac-recent-actions: every OFAC 'Recent Action' (dated sanctions designations, delistings, general licenses, advisories).

https://ofac.treasury.gov/recent-actions is a paged list (?page=N, about 9 to 10 rows per page, newest first) that links one
page per action date, /recent-actions/YYYYMMDD, back to about 2011. Each page has the release date, a link to the Treasury
press release, a heading (for example 'Cyber-related Designations; Russia-related General License Issued') and the full body
(list additions with names, addresses, identifiers and program tags; general-license text; FAQ changes). They are the dated
events that move sanctioned issuers, banks, commodities and shipping rates; the SDN list itself is in ofac-sdn.

Output: list/page-NNNN.html (raw index pages) and actions/YYYYMMDD[-suffix].html (the <main> block of each action page).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest actions (one or two index pages)
  limit=None -> every index page until an empty page, every action (resumable: existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

ROOT = "https://ofac.treasury.gov"
LINK = re.compile(r'href="(/recent-actions/(\d{8}[^"/]*))"')


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    (out / "list").mkdir(parents=True, exist_ok=True)
    (out / "actions").mkdir(parents=True, exist_ok=True)
    files, n, page = [], 0, 0
    while True:
        lp = out / "list" / ("page-%04d.html" % page)
        if not lp.exists() or limit:
            lp.write_bytes(http.get(ROOT + "/recent-actions", params={"page": page}).content)
        ids = []
        for _, aid in LINK.findall(lp.read_text(encoding="utf-8", errors="replace")):
            if aid not in ids:
                ids.append(aid)
        if not ids:
            break
        for aid in ids:
            if limit and n >= limit:
                break
            dest = out / "actions" / (aid + ".html")
            if not dest.exists():
                h = http.get(ROOT + "/recent-actions/" + aid).text
                a = h.find("<main")
                b = h.find("</main>", a)
                dest.write_text(h[a : b + 7] if a >= 0 and b > a else h, encoding="utf-8")
            files.append(str(dest))
            n += 1
        if limit and n >= limit:
            break
        page += 1
    return {"files": files[:20], "records": n, "notes": "%d action pages from %d index pages" % (n, page + 1)}
