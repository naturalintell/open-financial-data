"""Fetch irs-pension-funding-segment-rates: IRS interest rates for defined-benefit pension funding (IRC 430(h) segment rates).

Pages (re-read every run, raw HTML saved plus every <table> parsed to JSON lines):
  https://www.irs.gov/retirement-plans/pension-plan-funding-segment-rates        current Tables 1A-3B (ARP/IIJA and pre-ARP rules)
  https://www.irs.gov/retirement-plans/historical-funding-segment-rate-tables    pre-2014 and historical monthly tables

fetch(out_dir, limit=None)
  limit=N    -> sample mode: stop after N parsed tables (both pages are still downloaded once)
  limit=None -> all tables on both pages
"""

import json
from html.parser import HTMLParser
from pathlib import Path

from ofd import http

PAGES = [
    "https://www.irs.gov/retirement-plans/pension-plan-funding-segment-rates",
    "https://www.irs.gov/retirement-plans/historical-funding-segment-rate-tables",
]


class _Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables, self._t, self._row, self._cell, self._heading = [], None, None, None, ""
        self._in_h = False
        self._htxt = []

    def handle_starttag(self, tag, attrs):
        if tag in ("h2", "h3", "h4", "caption"):
            self._in_h, self._htxt = True, []
        elif tag == "table":
            self._t = {"heading": self._heading, "rows": []}
        elif tag == "tr" and self._t is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag):
        if tag in ("h2", "h3", "h4", "caption") and self._in_h:
            self._in_h = False
            txt = " ".join("".join(self._htxt).split())
            if txt:
                self._heading = txt
                if self._t is not None and not self._t["heading"]:
                    self._t["heading"] = txt
        elif tag in ("td", "th") and self._cell is not None and self._row is not None:
            self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif tag == "tr" and self._row is not None and self._t is not None:
            if any(self._row):
                self._t["rows"].append(self._row)
            self._row = None
        elif tag == "table" and self._t is not None:
            self.tables.append(self._t)
            self._t = None

    def handle_data(self, data):
        if self._in_h:
            self._htxt.append(data)
        if self._cell is not None:
            self._cell.append(data)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    out = out_dir / "tables.jsonl"
    with out.open("w", encoding="utf-8") as fh:
        for page in PAGES:
            html = http.get_text(page)
            raw = out_dir / (page.rsplit("/", 1)[1] + ".html")
            raw.write_text(html, encoding="utf-8")
            files.append(str(raw))
            p = _Tables()
            p.feed(html)
            for t in p.tables:
                if limit is not None and n >= limit:
                    break
                t["page"] = page
                fh.write(json.dumps(t) + "\n")
                n += 1
    files.append(str(out))
    return {"files": files, "records": n, "notes": "%d tables parsed from 2 IRS pages" % n}
