"""Fetch za-fais-ombud-determinations: South African FAIS Ombud published determinations (2005/06 to date).

The determinations page lists every determination in one HTML table (year, category, complainant, respondent FSP, date, PDF link).
The metadata JSONL written here omits the complainant column (natural persons); PDFs are redacted by the Ombud.

fetch(out_dir, limit=None):
  limit=N    -> sample: metadata for all rows, plus the N newest PDFs
  limit=None -> metadata and every PDF; resumable by filename
"""

import json
import re
from pathlib import Path
from urllib.parse import quote, unquote

from ofd import http

BASE = "https://www.faisombud.co.za"
PAGE = BASE + "/determinations/"
ROW = re.compile(r"<tr[^>]*>(.*?)</tr>", re.S)
CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)


def _txt(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


def parse(html):
    rows = []
    for tr in ROW.findall(html):
        cells = CELL.findall(tr)
        if len(cells) < 6:
            continue
        links = re.findall(r'href="([^"]+)"', cells[5])
        rows.append(
            {
                "year": _txt(cells[0]),
                "category": _txt(cells[1]),
                "respondent": _txt(cells[3]),
                "date": _txt(cells[4]),
                "files": [l if l.startswith("http") else BASE + l for l in links],
            }
        )
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    pdf_dir = out_dir / "pdf"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE, timeout=180)
    rows = parse(html)
    meta = out_dir / "determinations.jsonl"
    with open(meta, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    files, n = [str(meta)], 0
    for r in rows:
        for url in r["files"]:
            if limit and n >= limit:
                break
            dest = pdf_dir / unquote(url.rsplit("/", 1)[1])
            if not dest.exists():
                try:
                    http.download(quote(url, safe=":/%"), dest, timeout=180)
                except http.FetchError:
                    continue
            files.append(str(dest))
            n += 1
    return {"files": files, "records": len(rows), "notes": "%d table rows; %d documents downloaded" % (len(rows), n)}
