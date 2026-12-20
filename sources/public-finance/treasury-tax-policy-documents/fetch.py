"""Fetch treasury-tax-policy-documents: Treasury Office of Tax Policy / Office of Tax Analysis publications.

Pages under https://home.treasury.gov/policy-issues/tax-policy/ (found through home.treasury.gov/sitemap.xml) link the
documents as PDF or XLSX under /system/files/: Greenbook revenue proposals (General Explanations), annual Tax Expenditures
(with Excel tables), OTA working papers and technical papers, Office of Tax Policy reports (Section 385, Pillar Two, TCJA
studies), FATCA agreements (IGAs), TIEAs, international documents, energy-community and opportunity-zone data.
The /treaties page is skipped: treaties are the separate node us-income-tax-treaties.

fetch(out_dir, limit=None)
  limit=N    -> the first N documents (page order, newest first on each page)
  limit=None -> all documents (about 800 files; resumable)
"""

import json
import re
from pathlib import Path

from ofd import http

SITEMAP = "https://home.treasury.gov/sitemap.xml"
SKIP = ("/treaties",)
LINK = re.compile(r"""<a\s[^>]*href=["']?([^\s>"']+\.(?:pdf|xlsx|xls|csv|zip))["']?[^>]*>(.*?)</a>""", re.I | re.S)


def tax_pages():
    xml = http.get_text(SITEMAP)
    pages = [u for u in re.findall(r"<loc>([^<]+)</loc>", xml) if "/policy-issues/tax-policy" in u]
    return [u for u in pages if not u.endswith(SKIP)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "files").mkdir(parents=True, exist_ok=True)
    rows, seen = [], set()
    for page in tax_pages():
        html = http.get_text(page)
        a = html.find("field--name-field-page-body")
        for href, label in LINK.findall(html[a if a > 0 else 0 :]):
            href = href if href.startswith("http") else "https://home.treasury.gov" + href
            if "treasury.gov" not in href or href in seen:
                continue
            seen.add(href)
            rows.append({"page": page, "url": href, "label": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", label)).strip()})
    if limit is not None:
        rows = rows[:limit]
    files = []
    for r in rows:
        dest = out_dir / "files" / r["url"].rsplit("/", 1)[-1]
        if not dest.exists():
            try:
                http.download(r["url"], dest, retries=2)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        r["file"] = "files/" + dest.name
        files.append(str(dest))
    (out_dir / "documents.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return {"files": files[:20], "records": len(files), "notes": "%d documents downloaded" % len(files)}
