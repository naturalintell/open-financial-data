"""Fetch crawl-fdic-bank-websites: Websites of every FDIC-insured bank, read from Common Crawl.

Raw material: the WEBADDR field of the FDIC BankFind institutions API (about 4,100 institutions with a website, about 4,080 registrable
domains). Step: look each domain up in the Common Crawl index, pull the captured pages and PDFs by byte range, extract body text. The result
is what banks publish about themselves: deposit account terms, fee schedules, privacy notices, CRA statements, rate pages, annual reports.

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
from pathlib import Path

from ofd import http
from ofd.kit import commoncrawl


def build_hosts(out_dir):
    """FDIC BankFind institutions (every insured institution ever, ACTIVE or not) -> registrable domains with their institution count."""
    hosts, off = {}, 0
    while True:
        r = http.get_json(
            "https://api.fdic.gov/banks/institutions",
            params={"fields": "CERT,NAME,WEBADDR,ACTIVE", "limit": 10000, "offset": off},
            timeout=120,
        )
        data = [x["data"] for x in r["data"]]
        for d in data:
            h = commoncrawl.host_of(d.get("WEBADDR"))
            if h:
                e = hosts.setdefault(commoncrawl.reg_domain(h), {"n": 0, "example": d.get("NAME", ""), "cert": d.get("CERT")})
                e["n"] += 1
        off += len(data)
        if not data or off >= r["meta"]["total"]:
            break
    with open(Path(out_dir) / "hosts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["domain", "institutions", "example_name", "fdic_cert"])
        for k in sorted(hosts):
            w.writerow([k, hosts[k]["n"], hosts[k]["example"], hosts[k]["cert"]])
    return hosts


def fetch(out_dir, limit=None):
    return commoncrawl.fetch_hosts(out_dir, limit, build_hosts)
