"""Fetch ssoar-repository: SSOAR GESIS Social Science Open Access Repository (German and English social science papers)

Harvests the repository's OAI-PMH endpoint (https://www.ssoar.info/OAIHandler/request) with metadataPrefix=xoai (Dublin Core plus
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

OAI = "https://www.ssoar.info/OAIHandler/request"
PREFIX = "xoai"
# Economics (DDC 330) and law (DDC 340) only; set OFD_SSOAR_SETS="" (empty) to harvest the whole repository.
SETS = (
    [x for x in os.environ.get("OFD_SSOAR_SETS", "ddc:330,ddc:340").split(",")] if os.environ.get("OFD_SSOAR_SETS", "x") != "" else [None]
)
HOST = "ssoar.info"
FT_PATTERN = re.compile(r"https?://www\.ssoar\.info/ssoar/bitstream/[^<\s\"']+\.(?:pdf\.txt|pdf)")
http.set_min_interval(HOST, 1.0)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    records, pages = oai_pmh.harvest(out_dir, OAI, PREFIX, limit, sets=SETS)
    files = [str(p) for p in sorted((out_dir / "oai").glob("page-*.xml"))]
    nft = 0
    if limit is not None or not os.environ.get("OFD_SKIP_FULLTEXT"):
        nft = oai_pmh.download_fulltext(out_dir, FT_PATTERN, min(3, limit) if limit is not None else None)
        files += [str(p) for p in sorted((out_dir / "fulltext").glob("*"))]
    return {"files": files, "records": records, "notes": "%d OAI pages, %d full-text files downloaded" % (pages, nft)}
