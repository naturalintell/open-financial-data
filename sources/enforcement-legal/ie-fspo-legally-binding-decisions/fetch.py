"""Fetch ie-fspo-legally-binding-decisions: Irish Financial Services and Pensions Ombudsman legally binding decisions.

fetch(out_dir, limit=None):
  limit=N    -> sample: list page 1 plus the first N decision PDFs
  limit=None -> every list page (25 decisions each, about 117 pages) as metadata JSONL and every decision PDF; resumable (existing PDFs skipped)
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.fspo.ie/complaint-outcomes/investigation-services/legally-binding-decisions/"
LIST = BASE + "display.asp"
PARAMS = {"conduct": 0, "decisionref": "", "dyear": 0, "outcome": 0, "product": 0, "sector": 0}
BLOCK = re.compile(r'<div class="decision col-12">(.*?)(?=<div class="decision col-12">|<div class="careers|\Z)', re.S)


def _clean(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


def parse(html):
    rows = []
    for blk in BLOCK.findall(html):
        m = re.search(r'href="([^"]+/documents/([\w\-]+)\.pdf)"', blk)
        if not m:
            continue
        row = {"decision_ref": m.group(2), "pdf_url": m.group(1).replace("http://", "https://")}
        t = re.search(r"<h3>.*?</h3>", blk, re.S)
        row["title"] = _clean(t.group(0)) if t else ""
        for label, key in (
            ("Sector", "sector"),
            ("Product/Service", "product"),
            ("Primary Conduct Complained Of", "primary_conduct"),
            ("Outcome", "outcome"),
            ("All Conducts Complained Of", "all_conducts"),
        ):
            mm = re.search(r"<span>%s:</span>(.*?)</p" % re.escape(label), blk, re.S)
            row[key] = _clean(mm.group(1)) if mm else ""
        rows.append(row)
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    pdf_dir = out_dir / "pdf"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    meta = out_dir / "decisions.jsonl"
    rows, page, last = [], 1, None
    while True:
        html = http.get_text(LIST, params=dict(PARAMS, mypage=page))
        if last is None:
            m = re.search(r"mypage=(\d+)\"[^>]*>Last", html)
            last = int(m.group(1)) if m else 1
        rows.extend(parse(html))
        if page >= last or (limit and len(rows) >= limit):
            break
        page += 1
    if limit:
        rows = rows[:limit]
    files, n_pdf = [], 0
    with open(meta, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    files.append(str(meta))
    for r in rows:
        dest = pdf_dir / (r["decision_ref"] + ".pdf")
        if not dest.exists():
            try:
                http.download(r["pdf_url"], dest, timeout=120)
            except http.FetchError:
                continue
        files.append(str(dest))
        n_pdf += 1
    return {"files": files, "records": len(rows), "notes": "%d list pages read of %s; %d PDFs" % (page, last, n_pdf)}
