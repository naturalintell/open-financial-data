"""Fetch indian-ibbi-insolvency: Insolvency and Bankruptcy Board of India (IBBI) public announcements and orders.

ibbi.gov.in serves paginated HTML tables (20 rows per page, ?page=N):
  public-announcement   CIRP / liquidation public announcements: corporate debtor, applicant, insolvency professional,
                        dates, link to the announcement PDF (about 15,000 rows)
  orders/nclt, orders/nclat, orders/ibbi, orders/supreme-court, orders/high-courts, orders/drat, orders/drts,
  orders/ipa-rvo, orders/other-courts
                        order listings (date, subject naming the corporate debtor, PDF link)
Rows are parsed into JSON lines; PDFs are linked, not downloaded (a later stage).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N pages of each listing
  limit=None -> every page of every listing; per-listing files are written page by page; a rerun resumes at the last written page and skips
                listings that have a .done marker
"""

import html
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://ibbi.gov.in/"
LISTINGS = [
    "public-announcement",
    "orders/nclt",
    "orders/nclat",
    "orders/ibbi",
    "orders/supreme-court",
    "orders/high-courts",
    "orders/drat",
    "orders/drts",
    "orders/ipa-rvo",
    "orders/other-courts",
]


def _clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _rows(page_html):
    table = re.search(r"<table.*?</table>", page_html, re.S)
    if not table:
        return []
    tbl = re.sub(r"<!--.*?-->", "", table.group(0), flags=re.S)  # a commented-out S. No. column breaks alignment
    heads = [_clean(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", tbl, re.S)]
    out = []
    body = tbl.split("</thead>", 1)[-1]
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if not tds:
            continue
        links = re.findall(r'href=["\']?([^"\'\s>]+\.(?:pdf|PDF)[^"\'\s>]*)', tr)
        vals = [_clean(t) for t in tds]
        row = {(heads[i] if i < len(heads) else "col%d" % i): v for i, v in enumerate(vals)}
        row["pdf_links"] = links
        out.append(row)
    return out


def _last_page(page_html):
    pages = [int(x) for x in re.findall(r"page=(\d+)", page_html)]
    return max(pages) if pages else 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total, notes = [], 0, []
    for name in LISTINGS:
        slug = name.replace("/", "-")
        dest = out_dir / (slug + ".jsonl")
        done = out_dir / (slug + ".done")
        if limit is None and done.exists():
            files.append(str(dest))
            continue
        first = http.get_text(BASE + name)
        last = _last_page(first)
        npages = last if limit is None else min(limit, last)
        # resume: keep the rows of fully written pages, redo the last (possibly partial) page
        kept, start = [], 1
        if limit is None and dest.exists():
            for line in dest.read_text(encoding="utf-8").splitlines():
                try:
                    kept.append((json.loads(line)["page"], line))
                except (ValueError, KeyError):
                    pass
            if kept:
                start = max(pg for pg, _ in kept)
                kept = [(pg, ln) for pg, ln in kept if pg < start]
        n = len(kept)
        with open(dest, "w", encoding="utf-8") as fh:
            for _, ln in kept:
                fh.write(ln + "\n")
            for p in range(start, npages + 1):
                page_html = first if p == 1 else http.get_text(BASE + name, params={"page": p})
                for r in _rows(page_html):
                    r["page"] = p
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                    n += 1
                fh.flush()
        if limit is None:
            done.write_text("ok")
        files.append(str(dest))
        total += n
        notes.append("%s: %d rows from %d of %d pages" % (name, n, npages, last))
    return {"files": files, "records": total, "notes": "; ".join(notes)}
