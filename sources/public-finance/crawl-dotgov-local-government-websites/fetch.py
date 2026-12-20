"""Fetch crawl-dotgov-local-government-websites: Websites of US cities, counties, states and special districts (.gov), read from Common Crawl.

Raw material: the CISA dotgov-data registry of every .gov domain (CC0), about 15,800 non-federal domains. Step: Common Crawl lookup by
domain, byte-range pull of pages and PDFs, body text. Local governments publish their budgets, annual comprehensive financial reports,
investment policies, tax and fee schedules and council packets on these hosts, as HTML and PDF.

fetch(out_dir, limit=None)
  limit=N    -> sample: the host list is built in full (it is cheap), then N hosts spread evenly through it are looked up in
                ONE crawl (CC-MAIN-2026-43) and up to 3 HTML pages and 1 PDF per host are pulled from the WARCs by byte range and
                turned into text (pages.jsonl; PDF text needs poppler's pdftotext, the raw PDFs are saved anyway).
  limit=None -> every host in the list x the newest OFD_CRAWLS crawls (env, default 4), resumable per (crawl, host); up to
                200 HTML pages and 50 PDFs per host-crawl. A complete build runs the same join over the columnar index
                (DuckDB/Athena on s3://commoncrawl/cc-index/table/cc-main/warc/) next to the data; see source.json construction.
Be polite: data.commoncrawl.org answers 503 SlowDown when asked too fast; the helpers back off and run single-threaded.
"""

import csv
import io
import re
from pathlib import Path

from ofd import http
from ofd.kit import commoncrawl


_PRIVATE_ORG = re.compile(
    r"court|judicial|judge|sheriff|police|prosecut|attorney|jail|inmate|corrections|probation|coroner|"
    r"child support|family services|\bcps\b|911|emergency|school|health|hospital|clerk of",
    re.I,
)


def build_hosts(out_dir):
    """CISA dotgov-data current-full.csv (CC0): every .gov domain with its organisation type. Keep city, county, state and special-district
    domains (the people who publish budgets, ACFRs, bond official statements, investment policies). The contact email column is dropped."""
    txt = http.get_text("https://raw.githubusercontent.com/cisagov/dotgov-data/main/current-full.csv", timeout=120)
    hosts = {}
    for r in csv.DictReader(io.StringIO(txt)):
        if r["Domain type"] in ("City", "County", "State or territory", "Special district", "Interstate", "Tribal"):
            if _PRIVATE_ORG.search(r["Organization name"] or "") or _PRIVATE_ORG.search(r["Domain name"] or ""):
                continue  # courts, police, jails, prosecutors, child and family services: case and personal records, not corpus material
            hosts[r["Domain name"].strip().lower()] = {"type": r["Domain type"], "org": r["Organization name"], "state": r["State"]}
    with open(Path(out_dir) / "hosts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["domain", "type", "organization", "state"])
        for k in sorted(hosts):
            w.writerow([k, hosts[k]["type"], hosts[k]["org"], hosts[k]["state"]])
    return hosts


def fetch(out_dir, limit=None):
    return commoncrawl.fetch_hosts(out_dir, limit, build_hosts)
