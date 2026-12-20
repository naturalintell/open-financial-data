"""Fetch eba-eu-wide-stress-test: documents of every EBA / CEBS EU-wide bank stress test (2010, 2011, 2014, 2016,
2018, 2021, 2023, 2025 results; 2027 exercise templates and methodology): methodological notes, scenarios, templates,
Q&As, press releases, summary reports and the bank-by-bank result PDFs (named by country code and LEI).

Each exercise has its own page on eba.europa.eu listing the linked files. The fetcher reads those pages,
collects every pdf/xls/xlsx/csv/zip link, and saves them under <year>/.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N files (csv/xlsx first, each cut at 1.5 MB) for the newest three exercises
                plus the page HTML of every exercise
  limit=None -> every linked document of every exercise page (resumable, existing files skipped)
"""

import re
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit

from ofd import http

ROOT = "https://www.eba.europa.eu"
S = ROOT + "/risk-and-data-analysis/risk-analysis/eu-wide-stress-testing/"
PAGES = {  # newest first
    "2027": S.rstrip("/"),
    "2025": ROOT + "/eu-wide-stress-test-2025",
    "2023": ROOT + "/risk-and-data-analysis/risk-analysis/2025-eu-wide-stress-testing/stress-test-2023",
    "2021": S + "stress-tests-2021",
    "2020": S + "eu-wide-stress-testing-2020",
    "2018": S + "eu-wide-stress-testing-2018",
    "2016": S + "eu-wide-stress-testing-2016",
    "2014": S + "eu-wide-stress-testing-2014",
    "2011": S + "eu-wide-stress-testing-2011",
    "2010": S + "eu-wide-stress-testing-2010",
}
HREF = re.compile(r'href="#?([^"]+\.(?:pdf|xlsx?|csv|zip)(?:/[0-9a-f-]{36})?)"', re.I)


def _name(url):
    path = unquote(urlsplit(url).path)
    parts = [p for p in path.split("/") if p]
    name = parts[-1]
    if re.fullmatch(r"[0-9a-f-]{36}", name) and len(parts) > 1:  # legacy document-library links end in a uuid
        name = parts[-2]
    return re.sub(r"[^A-Za-z0-9._+-]+", "_", name)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for idx, (year, page) in enumerate(PAGES.items()):
        d = out_dir / year
        d.mkdir(exist_ok=True)
        html = http.get_text(page)
        (d / "page.html").write_text(html, encoding="utf-8")
        files.append(str(d / "page.html"))
        if limit is not None and idx >= 3:
            continue
        links, seen = [], set()
        for h in HREF.findall(html):
            u = urljoin(ROOT, quote(h, safe="/%:?=&+#@-_.~"))
            nm = _name(u)
            if nm not in seen:
                seen.add(nm)
                links.append((nm, u))
        if limit is not None:  # data files first, then PDFs; truncate big ones to 1.5 MB
            links.sort(key=lambda kv: (not kv[0].lower().endswith(".csv"), kv[0].lower().endswith(".pdf")))
            links = links[: int(limit)]
        for nm, u in links:
            dest = d / nm
            if not dest.exists():
                try:
                    http.download(u, dest, max_bytes=1_500_000 if limit is not None else None, resume=limit is None)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            files.append(str(dest))
            n += 1
    return {"files": files, "records": n, "notes": "%d documents from %d exercise pages" % (n, len(PAGES))}
