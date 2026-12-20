"""Fetch uk-hmrc-venture-capital-schemes-statistics: HMRC official statistics on the UK's tax-advantaged
venture schemes (EIS, SEIS, SITR, Venture Capital Trusts): amounts raised, number of companies and investors,
by sector, region and company age, with annual commentary.

Uses GOV.UK's public Search API to list the publications and the Content API to read each one:
  https://www.gov.uk/api/search.json   https://www.gov.uk/api/content/<base_path>
Each publication's content JSON (HTML body with the commentary) is saved, and every attachment
(ODS/XLSX/CSV/PDF statistical tables) is downloaded from assets.publishing.service.gov.uk.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest publications (content JSON + attachments)
  limit=None -> every matching publication back to 2010s releases
"""

import json
import re
from pathlib import Path

from ofd import http

SEARCH = "https://www.gov.uk/api/search.json"
CONTENT = "https://www.gov.uk/api/content"
QUERIES = [
    "enterprise investment scheme statistics",
    "venture capital trusts statistics",
    "seed enterprise investment scheme statistics",
    "venture capital schemes statistics",
]
WANT = re.compile(r"/(enterprise-investment-scheme|seed-enterprise|venture-capital|social-investment-tax-relief)", re.I)
BINARY = re.compile(r"\.(ods|xlsx?|csv|pdf)(\?|$)", re.I)


def _find(base_paths=None):
    found = {}
    for q in QUERIES:
        start = 0
        while True:
            r = http.get_json(
                SEARCH,
                params={
                    "q": q,
                    "count": 100,
                    "start": start,
                    "filter_organisations": "hm-revenue-customs",
                    "fields": "link,title,public_timestamp",
                },
            )
            for it in r.get("results", []):
                if it["link"].startswith("/government/statistics/") and WANT.search(it["link"]):
                    found[it["link"]] = (it.get("public_timestamp", ""), it.get("title", ""))
            start += 100
            if start >= min(r.get("total", 0), 300):
                break
    return sorted(found.items(), key=lambda kv: kv[1][0], reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    pubs = _find()
    if limit is not None:
        pubs = pubs[:limit]
    files, n = [], 0
    for link, (ts, title) in pubs:
        try:
            doc = http.get_json(CONTENT + link)
        except http.FetchError as e:
            if e.status == 404:
                continue
            raise
        slug = link.strip("/").split("/")[-1][:100]
        jf = out_dir / (slug + ".json")
        jf.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        files.append(str(jf))
        n += 1
        atts = (doc.get("details") or {}).get("attachments") or []
        for a in atts:
            url = a.get("url") or ""
            if url.startswith("/"):
                url = "https://www.gov.uk" + url
            if BINARY.search(url):
                dest = out_dir / "attachments" / url.split("?")[0].rsplit("/", 1)[-1]
                if not dest.exists():
                    http.download(url, dest)
                files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d publications; %d files" % (n, len(files))}
