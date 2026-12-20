"""Fetch bis-export-enforcement-orders: US Commerce Dept Bureau of Industry and Security export-enforcement orders.

https://www.bis.gov/enforcement/export-violations is one HTML table (~1,130 rows, 2007-present) of Case ID (E####), respondent
name and order date, with each Case ID linking to the order PDF (/media/documents/<name>.pdf): settlement and penalty orders, denial
orders, temporary denial orders (e.g. Russian airlines) and their renewals. https://www.bis.gov/enforcement/charging-letters lists
charging letters (/media/<n> or /media/documents/<name>.pdf) in a second small table.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest rows of the export-violations table and their PDFs
  limit=None -> both tables and every linked PDF (resumable; existing files are skipped)
"""

import html
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.bis.gov"
PAGES = {"export-violations": "/enforcement/export-violations", "charging-letters": "/enforcement/charging-letters"}


def _t(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def _rows(page, name):
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) < 3:
            continue
        links = [html.unescape(x) for x in re.findall(r'href="(/media/[^"]+)"', tr)]
        out.append({"table": name, "id_or_no": _t(tds[0]), "name": _t(tds[1]), "date": _t(tds[2]), "links": list(dict.fromkeys(links))})
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    rows = []
    for name, path in PAGES.items():
        page = http.get_text(BASE + path)
        (out_dir / (name + ".html")).write_text(page, encoding="utf-8")
        rows.extend(_rows(page, name))
        if limit is not None:
            break
    if limit is not None:
        rows = rows[:limit]
    idx = out_dir / "orders.jsonl"
    files, got = [str(idx)], 0
    with open(idx, "w", encoding="utf-8") as fh:
        for r in rows:
            r["files"] = []
            for link in r["links"]:
                dest = out_dir / "pdf" / re.sub(r"[^A-Za-z0-9._-]+", "_", link.strip("/"))
                if not dest.suffix:
                    dest = dest.with_name(dest.name + ".pdf")
                if not dest.exists():
                    try:
                        http.download(BASE + link, dest, retries=2)
                    except http.FetchError as e:
                        if e.status in (403, 404):
                            continue
                        raise
                files.append(str(dest))
                r["files"].append(dest.name)
                got += 1
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    return {"files": files, "records": len(rows), "notes": "%d PDFs downloaded" % got}
