"""Fetch sba-sbic: SBA's public directory of licensed Small Business Investment Companies.

The directory is a paginated Drupal view (10 funds per page). Each page is saved as raw HTML and
the table rows are parsed into funds.jsonl. Personal contact names/phones/emails are NOT kept.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N funds (reads page 0, then more pages if N > page size)
  limit=None -> every page until the view returns no rows
"""

import html as _html
import json
import re
from pathlib import Path

from ofd import http

URL = "https://legacy.sba.gov/funding-programs/investment-capital/sbic-directory"  # www.sba.gov 404s on ?page=N
ROW = re.compile(r"<tr>\s*(<td.*?)</tr>", re.S)
CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
FIELDS = [
    "name_location",
    "vintage_year",
    "fund_size_usd",
    "average_investment_usd",
    "investment_strategy",
    "fund_style",
    "making_new_investments",
]


def _text(s):
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    return _html.unescape(s).strip()


def _num(s):
    d = re.sub(r"[^\d]", "", s or "")
    return int(d) if d else None


def parse_page(page_html):
    rows = []
    body = page_html.split("<tbody", 1)[-1]
    for m in ROW.finditer(body):
        cells = [_text(c) for c in CELL.findall(m.group(1))]
        if len(cells) < 7:
            continue
        lines = [x.strip() for x in cells[0].split("\n") if x.strip()]
        rec = {
            "name": lines[0] if lines else None,
            "city_state": lines[1] if len(lines) > 1 else None,
            "managed_by": next((lines[i + 1] for i, x in enumerate(lines) if x.startswith("Managed by")), None)
            or (lines[-1] if len(lines) > 2 else None),
            "vintage_year": int(cells[1]) if cells[1].isdigit() else None,
            "fund_size_usd": _num(cells[2]),
            "average_investment_usd": _num(cells[3]),
            "investment_strategy": cells[4] or None,
            "fund_style": cells[5] or None,
            "making_new_investments": cells[6].strip().lower() == "yes",
        }
        rows.append(rec)
    return rows


def _params(page):
    return {"page": page} if page else None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "html").mkdir(parents=True, exist_ok=True)
    out = out_dir / "funds.jsonl"
    seen, n, page, files = set(), 0, 0, [str(out)]
    with open(out, "w", encoding="utf-8") as fh:
        while True:
            h = http.get_text(URL, params=_params(page))
            (out_dir / "html" / ("page%03d.html" % page)).write_text(h, encoding="utf-8")
            rows = parse_page(h)
            new = [r for r in rows if (r["name"], r["vintage_year"]) not in seen]
            if not new:
                break
            for r in new:
                seen.add((r["name"], r["vintage_year"]))
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
                if limit is not None and n >= limit:
                    return {"files": files, "records": n, "notes": "stopped at limit; raw html pages in html/"}
            page += 1
            if page > 500:
                break
    return {"files": files, "records": n, "notes": "%d pages" % page}
