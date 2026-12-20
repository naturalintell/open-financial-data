"""Fetch hk-sfc-vatp-register: Hong Kong SFC lists of licensed virtual asset trading platforms and applicants.

One server-rendered page (SFC "Lists of virtual asset trading platforms") holds the list of SFC-licensed VATPs
(CE reference, company, platform name, licence date), the list of VATP applicants, and lists of platforms the SFC
flags as unlicensed or closing down. Every table is parsed into rows (tables.jsonl, each row carrying the nearest
preceding heading) and the raw HTML is kept. Related SFC pages on virtual assets (circulars, FAQs) are linked from it.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows per table (the page is still read in full: one request)
  limit=None -> all rows of all tables
"""

import html
import json
import re
from pathlib import Path

from ofd import http

PAGE = (
    "https://www.sfc.hk/en/Welcome-to-the-Fintech-Contact-Point/Virtual-assets/"
    "Virtual-asset-trading-platforms-operators/Lists-of-virtual-asset-trading-platforms"
)


def _text(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment)).replace("\xa0", " ")).strip()


def parse_tables(page):
    rows_out = []
    pos = 0
    for ti, m in enumerate(re.finditer(r"<table.*?</table>", page, flags=re.S | re.I)):
        before = page[pos : m.start()]
        heads = re.findall(r"<(?:h[1-6]|strong|b|p)[^>]*>(.*?)</(?:h[1-6]|strong|b|p)>", before, flags=re.S | re.I)
        heading = next((t for t in (_text(h) for h in reversed(heads)) if 8 < len(t) < 160), "")
        pos = m.end()
        header = None
        for row in re.findall(r"<tr.*?</tr>", m.group(0), flags=re.S | re.I):
            cells = [_text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.S | re.I)]
            if not any(cells):
                continue
            if "English" in cells and "Chinese" in cells:
                continue  # second header row of the licensed list
            if header is None:
                header = cells
                continue
            rows_out.append({"table": ti, "heading": heading, "header": header, "cells": cells})
    return rows_out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    page = http.get_text(PAGE, max_bytes=5_000_000)
    (out_dir / "vatp_lists.html").write_text(page, encoding="utf-8")
    rows = parse_tables(page)
    if limit is not None:
        seen, kept = {}, []
        for r in rows:
            seen[r["table"]] = seen.get(r["table"], 0) + 1
            if seen[r["table"]] <= limit:
                kept.append(r)
        rows = kept
    (out_dir / "tables.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {
        "files": [str(out_dir / "vatp_lists.html"), str(out_dir / "tables.jsonl")],
        "records": len(rows),
        "notes": "%d table rows across %d tables" % (len(rows), len({r["table"] for r in rows})),
    }
