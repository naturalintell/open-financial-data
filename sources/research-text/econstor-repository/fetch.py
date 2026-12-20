"""Fetch econstor-repository: EconStor open-access economics repository (ZBU/ZBW): working papers, articles, theses

Harvests the repository's OAI-PMH endpoint (https://www.econstor.eu/oai/request) with metadataPrefix=xoai (Dublin Core plus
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

OAI = "https://www.econstor.eu/oai/request"
PREFIX = "xoai"
HOST = "econstor.eu"
FT_PATTERN = re.compile(r"https://www\.econstor\.eu/bitstream/[^<\s\"']+\.(?:pdf\.txt|pdf)")
http.set_min_interval(HOST, 1.0)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    records, pages = oai_pmh.harvest(out_dir, OAI, PREFIX, limit)
    files = [str(p) for p in sorted((out_dir / "oai").glob("page-*.xml"))]
    nft = 0
    if limit is not None or not os.environ.get("OFD_SKIP_FULLTEXT"):
        nft = oai_pmh.download_fulltext(out_dir, FT_PATTERN, min(3, limit) if limit is not None else None)
        files += [str(p) for p in sorted((out_dir / "fulltext").glob("*"))]
    return {"files": files, "records": records, "notes": "%d OAI pages, %d full-text files downloaded" % (pages, nft)}
