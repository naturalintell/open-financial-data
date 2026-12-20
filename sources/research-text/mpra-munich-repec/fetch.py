"""Fetch mpra-munich-repec: Munich Personal RePEc Archive (MPRA) via OAI-PMH, about 63,000 open economics papers.

Metadata (oai_dc: title, authors, abstract, JEL subjects, full-text PDF URL) is harvested page by page (100 records
per page) with resumption tokens and saved as raw OAI XML. Full-text PDFs (about 0.3 to 1 MB each) are downloaded for every
record on the pages fetched in a full run (limit=None); set MPRA_PDFS=0 to harvest metadata only. Sample mode
downloads three PDFs so that the full-text path is exercised.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: ceil(N/100) OAI pages, plus 3 PDFs
  limit=None -> the entire archive (about 630 pages) plus every linked PDF, resumable (existing files are skipped)
"""

import html
import os
import re
from pathlib import Path

from ofd import http

OAI = "https://mpra.ub.uni-muenchen.de/cgi/oai2"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "oai").mkdir(parents=True, exist_ok=True)
    max_pages = None if limit is None else max(1, -(-limit // 100))
    want_pdfs = limit is None and os.environ.get("MPRA_PDFS") != "0"
    files, records, pdfs, page_no = [], 0, 0, 0
    params = {"verb": "ListRecords", "metadataPrefix": "oai_dc"}
    while True:
        page_no += 1
        dest = out_dir / "oai" / ("page%04d.xml" % page_no)
        if dest.exists():
            xml = dest.read_text(encoding="utf-8")
        else:
            xml = http.get_text(OAI, params=params, timeout=180)
            dest.write_text(xml, encoding="utf-8")
        files.append(str(dest))
        records += xml.count("<record>")
        urls = re.findall(r"<dc:identifier>(https://mpra\.ub\.uni-muenchen\.de/\d+/\d+/[^<]+\.pdf)</dc:identifier>", xml)
        todo = urls if want_pdfs else (urls[:3] if page_no == 1 and limit is not None else [])
        for u in todo:
            pdf = out_dir / "pdf" / u.rsplit("/", 1)[-1]
            if not pdf.exists():
                try:
                    http.download(u, pdf)
                except http.FetchError:
                    continue
            pdfs += 1
        m = re.search(r"<resumptionToken[^>]*>([^<]+)</resumptionToken>", xml)
        if not m or (max_pages and page_no >= max_pages):
            break
        params = {"verb": "ListRecords", "resumptionToken": html.unescape(m.group(1))}
    return {"files": files[:60], "records": records, "notes": "%d OAI pages, %d PDFs downloaded" % (page_no, pdfs)}
