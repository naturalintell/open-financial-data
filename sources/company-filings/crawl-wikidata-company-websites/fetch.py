"""Fetch crawl-wikidata-company-websites: Websites of Wikidata companies with a LEI, listing, CIK, ticker or bank class, read from Common Crawl.

Raw material: the official-website property (P856) of Wikidata items that are identifiable firms (LEI, stock exchange, SEC CIK, ticker, or a
bank). Wikidata is CC0 and its public SPARQL endpoint pages freely. Step: registrable domains from P856, then the Common Crawl lookup and text
extraction. Reaches listed issuers' investor-relations pages, annual and sustainability reports and press releases worldwide.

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
import time
import urllib.parse
from pathlib import Path

from ofd import http
from ofd.kit import commoncrawl


SPARQL = """SELECT ?c ?w WHERE { { ?c wdt:P1278 [] } UNION { ?c wdt:P414 [] } UNION { ?c wdt:P5531 [] } UNION { ?c wdt:P249 [] }
 UNION { ?c wdt:P31/wdt:P279* wd:Q22687 } ?c wdt:P856 ?w } ORDER BY ?c LIMIT %d OFFSET %d"""


def build_hosts(out_dir):
    """Wikidata items with an official website (P856) that carry a LEI (P1278), a stock exchange (P414), an SEC CIK (P5531),
    a ticker (P249) or are banks (Q22687 and subclasses) -> registrable domains. Paged by 10,000 (the public endpoint times out on a single big query)."""
    hosts, off, page = {}, 0, 10000
    while True:
        url = "https://query.wikidata.org/sparql?format=json&query=" + urllib.parse.quote(SPARQL % (page, off))
        for att in range(6):  # the public endpoint sometimes returns truncated JSON under load: retry the page
            try:
                b = http.get_json(url, timeout=180)["results"]["bindings"]
                break
            except (ValueError, http.FetchError, KeyError):
                if att == 5:
                    raise
                time.sleep(15 * (att + 1))
        for x in b:
            h = commoncrawl.host_of(x["w"]["value"])
            if h:
                e = hosts.setdefault(commoncrawl.reg_domain(h), {"qids": set()})
                e["qids"].add(x["c"]["value"].rsplit("/", 1)[-1])
        off += page
        if len(b) < page:
            break
    with open(Path(out_dir) / "hosts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["domain", "wikidata_items", "first_qid"])
        for k in sorted(hosts):
            w.writerow([k, len(hosts[k]["qids"]), sorted(hosts[k]["qids"])[0]])
    return hosts


def fetch(out_dir, limit=None):
    return commoncrawl.fetch_hosts(out_dir, limit, build_hosts)
