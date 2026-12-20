"""Fetch doab-books-directory: Directory of Open Access Books (DOAB): book and chapter metadata with links to full texts

Harvests the repository's OAI-PMH endpoint (https://directory.doabooks.org/oai/request) with metadataPrefix=oai_dc (Dublin Core plus
bitstream links), and by default stores metadata only; set OFD_DOAB_PDFS=1 to also download the publisher PDF linked in each record (hundreds of external hosts, unreliable).
Output:
  oai/page-NNNN.xml   raw OAI-PMH ListRecords pages (resumable, token kept in oai/token.txt)
  fulltext/<n>.<ext>  the repository text extraction (.txt) when it exists, else the PDF
fetch(out_dir, limit=None)
  limit=N    -> sample: first OAI page(s) until N records
  limit=None -> the whole directory (~1,300 pages)
OAI-PMH is polite at one request per ~1 s; full text downloads are one request per file.
"""

import os
import re
from pathlib import Path

from ofd import http
from ofd.kit import oai_pmh

OAI = "https://directory.doabooks.org/oai/request"
PREFIX = "oai_dc"
HOST = "directory.doabooks.org"
FT_PATTERN = re.compile(r"https?://[^<\s\"']+\.pdf")
http.set_min_interval(HOST, 1.0)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    records, pages = oai_pmh.harvest(out_dir, OAI, PREFIX, limit)
    files = [str(p) for p in sorted((out_dir / "oai").glob("page-*.xml"))]
    nft = 0
    if os.environ.get("OFD_DOAB_PDFS"):
        nft = oai_pmh.download_fulltext(out_dir, FT_PATTERN, min(3, limit) if limit is not None else None)
        files += [str(p) for p in sorted((out_dir / "fulltext").glob("*"))]
    return {"files": files, "records": records, "notes": "%d OAI pages, %d full-text files downloaded" % (pages, nft)}
