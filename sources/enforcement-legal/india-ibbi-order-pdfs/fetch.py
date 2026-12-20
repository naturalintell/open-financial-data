"""Fetch india-ibbi-order-pdfs: Insolvency and Bankruptcy Board of India (IBBI) order registers.

https://ibbi.gov.in/orders/<category>?page=<N>  (20 rows per page; table: date, subject link to /uploads/order/<hash>.pdf, remark)
Categories: nclt (about 32k orders of the National Company Law Tribunal benches: admissions, resolution plan approvals,
liquidations under the IBC), nclat (appeal tribunal), supreme-court, high-courts, ibbi (Board orders and disciplinary orders
against insolvency professionals), ipa-rvo (professional agencies and registered valuers), drat.
Also the legal framework registers: https://ibbi.gov.in/legal-framework/<act|rules|regulations?|circulars|guidelines|notifications>.
Each row's PDF is the order itself (English). The fetcher writes an index (orders_index.jsonl) and downloads the PDFs.

fetch(out_dir, limit=None)
  limit=N    -> N newest rows of the nclt, ibbi and supreme-court registers, and the PDFs of the first N rows of each
  limit=None -> every page of every category, then every PDF into pdf/<category>/<hash>.pdf (resumable: existing files skipped)
"""

import html as htmlmod
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://ibbi.gov.in"
ORDER_CATS = ["nclt", "nclat", "supreme-court", "high-courts", "ibbi", "ipa-rvo", "drat", "drts", "other-courts"]
LEGAL_CATS = ["act", "rules", "circulars", "guidelines", "notifications", "other-authorities"]
SAMPLE_CATS = [("orders", "nclt"), ("orders", "ibbi"), ("orders", "supreme-court")]
ROW = re.compile(r"<tr>\s*<td>\s*(\d+)\s*</td>(.*?)</tr>", re.S)
HREF = re.compile(r'href=["\']?([^"\' >]+\.pdf)["\']?[^>]*>(.*?)</a>', re.S | re.I)


def _clean(s):
    return re.sub(r"\s+", " ", htmlmod.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _rows(section, cat, page):
    html = http.get_text("%s/%s/%s" % (BASE, section, cat), params={"page": page} if page > 1 else None)
    out = []
    for _, body in ROW.findall(html):
        m = HREF.search(body)
        if not m:
            continue
        cells = re.findall(r"<td[^>]*>(.*?)</td>", body, re.S)
        size = re.search(r"\(([\d.]+ ?[KMG]B)\)", m.group(2))
        out.append(
            {
                "section": section,
                "category": cat,
                "date": _clean(cells[0]) if cells else None,
                "subject": _clean(re.sub(r"\([\d.]+ ?[KMG]B\)", "", m.group(2))),
                "remark": _clean(cells[-1]) if len(cells) > 2 else None,
                "pdf": m.group(1) if m.group(1).startswith("http") else BASE + m.group(1),
                "size": size.group(1) if size else None,
            }
        )
    return out, bool(re.search(r"page=%d\b" % (page + 1), html))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    index = out_dir / "orders_index.jsonl"
    cats = SAMPLE_CATS if limit is not None else [("orders", c) for c in ORDER_CATS] + [("legal-framework", c) for c in LEGAL_CATS]
    n, got, files = 0, 0, [str(index)]
    with open(index, "w" if limit is not None else "a", encoding="utf-8") as fh:
        for section, cat in cats:
            page, taken = 1, 0
            while True:
                try:
                    rows, more = _rows(section, cat, page)
                except http.FetchError as e:
                    if e.status == 404:
                        break
                    raise
                for r in rows:
                    dest = out_dir / "pdf" / cat / (r["pdf"].rsplit("/", 1)[-1])
                    if limit is None and dest.exists():
                        continue
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                    n += 1
                    taken += 1
                    if limit is None or taken <= 3:
                        try:
                            http.download(r["pdf"], str(dest), max_bytes=40_000_000)
                            got += 1
                            files.append(str(dest))
                        except http.FetchError:
                            pass
                    if limit is not None and taken >= limit:
                        break
                if (limit is not None and taken >= limit) or not rows or not more:
                    break
                page += 1
    return {"files": files, "records": n, "notes": "%d PDFs downloaded" % got}
