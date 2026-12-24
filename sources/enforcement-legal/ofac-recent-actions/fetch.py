"""Fetch ofac-recent-actions: every OFAC 'Recent Action' (dated sanctions designations, delistings, general licenses, advisories).

https://ofac.treasury.gov/recent-actions/index.json is the index the Recent Actions page loads in the browser: one entry per
action (about 3,200, back to 2001) with its date, category (sanctions list updates, regulations and guidance, enforcement
actions, general licenses, miscellaneous), title and page URL (mostly /recent-actions/YYYYMMDD/). Each page has the release
date, a link to the Treasury press release, a heading (for example 'Cyber-related Designations; Russia-related General
License Issued') and the full body (list additions with names, addresses, identifiers and program tags; general-license
text; FAQ changes). They are the dated events that move sanctioned issuers, banks, commodities and shipping rates; the SDN
list itself is in ofac-sdn.

Output: index.json (as published) and actions/<slug>.html (the <main> block of each action page, slug from its URL path).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the index and the N newest actions
  limit=None -> the index and every action (resumable: existing files skipped)
"""

import json
import re
from pathlib import Path

from ofd import http

ROOT = "https://ofac.treasury.gov"


def slug(url):
    """File name for an action URL: its path with slashes turned into '__'."""
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", url.strip("/").replace("/", "__"))


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    (out / "actions").mkdir(parents=True, exist_ok=True)
    raw = http.get(ROOT + "/recent-actions/index.json").content
    (out / "index.json").write_bytes(raw)
    actions = sorted(json.loads(raw), key=lambda a: a.get("date") or "", reverse=True)
    files, n, failed = [str(out / "index.json")], 0, 0
    for a in actions:
        if limit and n >= limit:
            break
        url = a.get("url") or ""
        if not url.startswith("/"):
            continue
        dest = out / "actions" / (slug(url) + ".html")
        if not dest.exists():
            try:
                h = http.get(ROOT + url).text
            except http.FetchError:
                failed += 1
                continue
            i = h.find("<main")
            j = h.find("</main>", i)
            dest.write_text(h[i : j + 7] if i >= 0 and j > i else h, encoding="utf-8")
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": n, "notes": "%d of %d actions in the index (%d failed)" % (n, len(actions), failed)}
