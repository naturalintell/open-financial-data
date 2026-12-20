"""Fetch wikipedia-index-constituent-changes: dated index membership changes (additions and removals) from Wikipedia.

Wikipedia keeps editor-maintained tables of index changes with effective date, ticker added, ticker removed and the reason
(acquisition, market-cap migration), each citing the index provider's announcement PDF:
  Historical components of the S&P 500 (changes since 1957), List of S&P 500 / 400 / 600 companies (with date-added column and
  past/announced changes), Historical components of the Dow Jones Industrial Average, Nasdaq-100, DAX, CAC 40, FTSE 100,
  EURO STOXX 50, Nikkei 225, Hang Seng Index, NIFTY 50.
Index inclusion is a classic event (announcement date != effective date) for price-pressure studies.

Uses the MediaWiki API action=parse&prop=wikitext (keyless, one request per page, a polite pause between pages, honest
User-Agent from the harness). Output: pages/<title>.wikitext plus pages/<title>.json with the page's revision metadata.
Later stages parse the wikitext tables.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N pages
  limit=None -> all pages (resumable: existing files skipped)
"""

import json
import re
import time
from pathlib import Path

from ofd import http

API = "https://en.wikipedia.org/w/api.php"
PAGES = [
    "Historical components of the S&P 500",
    "List of S&P 500 companies",
    "List of S&P 400 companies",
    "List of S&P 600 companies",
    "Historical components of the Dow Jones Industrial Average",
    "Nasdaq-100",
    "DAX",
    "CAC 40",
    "FTSE 100 Index",
    "EURO STOXX 50",
    "Nikkei 225",
    "Hang Seng Index",
    "NIFTY 50",
    "S&P/TSX Composite Index",
    "S&P/ASX 200",
]


def fetch(out_dir, limit=None):
    out = Path(out_dir) / "pages"
    out.mkdir(parents=True, exist_ok=True)
    files, chars = [], 0
    for title in PAGES[:limit] if limit else PAGES:
        slug = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")
        dest = out / (slug + ".wikitext")
        if not dest.exists():
            d = http.get_json(
                API,
                params={"action": "parse", "page": title, "prop": "wikitext|revid", "format": "json", "redirects": 1, "formatversion": 2},
            )
            p = d["parse"]
            dest.write_text(p["wikitext"], encoding="utf-8")
            (out / (slug + ".json")).write_text(json.dumps({"title": p["title"], "revid": p["revid"]}), encoding="utf-8")
            time.sleep(1.5)
        files.append(str(dest))
        chars += dest.stat().st_size
    return {"files": files, "records": len(files), "notes": "%d pages, %d bytes of wikitext" % (len(files), chars)}
