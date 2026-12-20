"""Fetch oapen-library-books: OAPEN Library open-access books and chapters (DSpace OAI-PMH + PDFs and text extractions)

Harvests the repository's OAI-PMH endpoint (https://library.oapen.org/oai/request) with metadataPrefix=xoai (Dublin Core plus
bitstream links), then downloads the full-text file of each record where one is exposed.
Output:
  oai/page-NNNN.xml   raw OAI-PMH ListRecords pages (resumable, token kept in oai/token.txt)
  fulltext/<n>.<ext>  the repository text extraction (.txt) when it exists, else the PDF
fetch(out_dir, limit=None)
  limit=N    -> sample: first OAI page(s) until N records, and full text of the first min(3, N) records
  limit=None -> the whole repository; set OFD_SKIP_FULLTEXT=1 to harvest metadata only.
OAI-PMH is polite at one request per ~1 s; full text downloads are one request per file.
"""

import os
import re
from pathlib import Path

from ofd import http
from ofd.kit import oai_pmh

OAI = "https://library.oapen.org/oai/request"
PREFIX = "xoai"
HOST = "library.oapen.org"
FT_PATTERN = re.compile(r"https://library\.oapen\.org/bitstream/[^<\s\"']+\.(?:pdf\.txt|pdf)")
http.set_min_interval(HOST, 1.5)
# Full-text downloads are limited to Thema subject codes K (economics, finance, business, management) and
# L (law); set OFD_FULLTEXT_FILTER=. to take every book instead.
FILTER = re.compile(os.environ.get("OFD_FULLTEXT_FILTER", r"thema EDItEUR::[KL] "))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    records, pages = oai_pmh.harvest(out_dir, OAI, PREFIX, limit)
    files = [str(p) for p in sorted((out_dir / "oai").glob("page-*.xml"))]
    nft = 0
    if limit is not None or not os.environ.get("OFD_SKIP_FULLTEXT"):
        nft = oai_pmh.download_fulltext(out_dir, FT_PATTERN, min(3, limit) if limit is not None else None, record_filter=FILTER)
        files += [str(p) for p in sorted((out_dir / "fulltext").glob("*"))]
    return {"files": files, "records": records, "notes": "%d OAI pages, %d full-text files downloaded" % (pages, nft)}
