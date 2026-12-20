"""Fetch fraser: FRASER (St. Louis Fed Federal Reserve Archival System for Economic Research) via its OAI-PMH feed.

FRASER (https://fraser.stlouisfed.org) holds ~5,200 digitised items (about 8,500 titles): Fed Board annual
reports, FOMC records, Federal Reserve Bulletins, Treasury and Congressional documents, economic statistics.
OAI-PMH (verb=ListRecords, metadataPrefix=mods) lists every item with its page URL and the "raw object" PDF.

robots.txt asks for Crawl-delay: 10, so this fetcher sleeps 10 s between requests to fraser.stlouisfed.org.

fetch(out_dir, limit=None)
  limit=N    -> one OAI page of set author:10 (Federal Open Market Committee items) and the PDF of its first item
  limit=None -> all OAI pages (100 records each), then GetRecord + PDF for every item (resumable; skips existing files)
"""

import re
import time
from pathlib import Path

from ofd import http

OAI = "https://fraser.stlouisfed.org/oai/"
BASE = "https://fraser.stlouisfed.org"
DELAY = 10.0
RAW = re.compile(r'<url access="raw object">([^<]+)</url>')
ITEM = re.compile(r"<identifier>(oai:fraser\.stlouisfed\.org:item:[0-9]+)</identifier>")
REC = re.compile(r"<record>.*?</record>", re.S)
TOKEN = re.compile(r"<resumptionToken[^>]*>([^<]+)</resumptionToken>")


def _get(url, **kw):
    time.sleep(DELAY)
    return http.get(url, **kw)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "oai").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    files, item_ids, n, page = [], [], 0, 0
    params = {"verb": "ListRecords", "metadataPrefix": "mods"}
    if limit is not None:
        params["set"] = "author:10"  # sample = FOMC records (items with PDFs come first); full run uses no set
    while True:
        dest = out_dir / "oai" / ("page_%04d.xml" % page)
        if dest.exists() and limit is None:
            xml = dest.read_text(encoding="utf-8")  # resume: reuse the saved page
        else:
            xml = _get(OAI, params=params).text
            dest.write_text(xml, encoding="utf-8")
        files.append(str(dest))
        recs = REC.findall(xml)
        n += len(recs)
        for r in recs:
            m_item = ITEM.search(r)
            if m_item:
                item_ids.append(m_item.group(1))
        m = TOKEN.search(xml)
        page += 1
        if not m or (limit is not None and n >= limit):
            break
        params = {"verb": "ListRecords", "resumptionToken": m.group(1)}
    n_pdf = 0
    (out_dir / "item_xml").mkdir(exist_ok=True)
    for ident in item_ids[: 1 if limit is not None else None]:
        # the raw-object (PDF) link only appears in GetRecord, not in ListRecords
        rec = out_dir / "item_xml" / (ident.rsplit(":", 1)[-1] + ".xml")
        if not rec.exists():
            rec.write_text(_get(OAI, params={"verb": "GetRecord", "metadataPrefix": "mods", "identifier": ident}).text, encoding="utf-8")
        for path in RAW.findall(rec.read_text(encoding="utf-8")):
            dest = out_dir / "pdf" / path.strip("/").replace("/", "__")
            if not dest.exists():
                time.sleep(DELAY)
                http.download(BASE + path, dest)
            files.append(str(dest))
            n_pdf += 1
    return {"files": files, "records": n, "notes": "%d OAI records, %d PDFs downloaded" % (n, n_pdf)}
