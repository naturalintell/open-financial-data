"""Fetch ofac-civil-penalties-enforcement: OFAC civil penalties and enforcement information (2003-present).

OFAC publishes one HTML page per year (/civil-penalties-and-enforcement-information/<YYYY>-enforcement-information) with a
table of every enforcement release: date, respondent, number of penalties/findings of violation, penalty total in USD, and a
link to the PDF (settlement agreement, penalty notice or finding of violation) at /media/<n>/download. The year pages are
discovered from the index page.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest table rows (and their PDFs) from the newest year page(s)
  limit=None -> every year page, a combined actions.jsonl, and every linked PDF (resumable; existing PDFs skipped)
"""

import html
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://ofac.treasury.gov"
INDEX = BASE + "/civil-penalties-and-enforcement-information"


def _txt(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def _rows(page, year):
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", page, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) < 4:
            continue
        m = re.search(r'href="(/media/\d+/download[^"]*)"', tds[0])
        out.append(
            {
                "year_page": year,
                "date": _txt(tds[0]),
                "respondent": _txt(tds[1]),
                "count": _txt(tds[2]),
                "total_usd": _txt(tds[3]),
                "pdf": (BASE + html.unescape(m.group(1))) if m else None,
                "pdf_title": (re.search(r'title="([^"]*)"', tds[0]) or [None, None])[1],
            }
        )
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    idx = http.get_text(INDEX)
    years = sorted(
        {int(y) for y in re.findall(r"/civil-penalties-and-enforcement-information/(\d{4})-enforcement-information", idx)}, reverse=True
    )
    # The browse bar lists the current year too, but its table sits on the index page itself (the year URL 404s).
    flat = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", idx))
    browse = re.search(r"Browse OFAC Enforcement Actions By Year((?: \| ?| ?20\d\d)+)", flat)
    listed = [int(y) for y in re.findall(r"20\d\d", browse.group(1))] if browse else []
    years = sorted(set(years) | set(listed[:1]), reverse=True)
    rows = []
    for y in years:
        try:
            page = http.get_text("%s/%d-enforcement-information" % (INDEX, y))
        except http.FetchError as e:
            if e.status != 404:
                raise
            page = idx  # current-year table is embedded in the index page
        (out_dir / ("year-%d.html" % y)).write_text(page, encoding="utf-8")
        rows.extend(_rows(page, y))
        if limit is not None and len(rows) >= limit:
            break
    if limit is not None:
        rows = rows[:limit]
    meta = out_dir / "actions.jsonl"
    with open(meta, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    files, got = [str(meta)], 0
    for r in rows:
        if not r["pdf"]:
            continue
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", (r["pdf_title"] or r["pdf"].split("/")[-2]))[:100]
        dest = out_dir / "pdf" / (r["pdf"].split("/")[-2] + "_" + name)
        if not dest.suffix:
            dest = dest.with_name(dest.name + ".pdf")
        if not dest.exists():
            try:
                http.download(r["pdf"], dest, retries=2)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        files.append(str(dest))
        got += 1
    return {"files": files, "records": len(rows), "notes": "%d year pages, %d PDFs downloaded" % (len(years) if limit is None else 1, got)}
