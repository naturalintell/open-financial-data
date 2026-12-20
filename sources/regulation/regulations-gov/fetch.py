"""Fetch regulations-gov: Regulations.gov dockets, rulemaking documents and public comments via the Mirrulations open bucket.

Regulations.gov's own API needs a key and is capped at 1,000 calls/hour. Mirrulations (Mirrulations project, AWS Open Data)
mirrors the same JSON records in a public S3 bucket that is readable anonymously over HTTPS, so no key is needed:

  raw-data/{AGENCY}/{DOCKET}/text-{DOCKET}/{docket|documents|comments}/{ID}.json   Regulations.gov v4 API records
  raw-data/{AGENCY}/{DOCKET}/text-{DOCKET}/{documents|comments}/{ID}_content.htm  full text of documents / comments
  raw-data/{AGENCY}/{DOCKET}/binary-{DOCKET}/...                                   original attachments (PDF, DOCX): NOT fetched here
  derived-data/{AGENCY}/{DOCKET}/mirrulations/extracted_txt/...                    text extracted from the attachments (pdfminer etc.)

Unit of work is a docket. Files are written under out_dir/{AGENCY}/{DOCKET}/ with the same relative layout.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N dockets of the finance agencies (CFPB first), capped at 60 comment files each
  limit=None -> every docket of every agency, all text and extracted attachment text (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

BUCKET = "https://mirrulations.s3.amazonaws.com/"
FINANCE_FIRST = ["CFPB", "SEC", "OCC", "FDIC", "CFTC", "FRS", "TREAS", "FINRA", "FHFA", "NCUA", "DOL", "FINCEN", "IRS", "EBSA"]
SAMPLE_FILES_PER_DOCKET = 60

_KEY = re.compile(r"<Key>([^<]*)</Key>")
_PFX = re.compile(r"<CommonPrefixes><Prefix>([^<]*)</Prefix>")
_TOKEN = re.compile(r"<NextContinuationToken>([^<]*)</NextContinuationToken>")


def _list(prefix, delimiter=None, max_items=None):
    """Anonymous S3 ListObjectsV2 over HTTPS. Returns (common_prefixes, keys)."""
    token, prefixes, keys = None, [], []
    while True:
        params = {"list-type": 2, "prefix": prefix, "max-keys": 1000}
        if delimiter:
            params["delimiter"] = delimiter
        if token:
            params["continuation-token"] = token
        body = http.get_text(BUCKET, params=params)
        prefixes += _PFX.findall(body)
        keys += _KEY.findall(body)
        m = _TOKEN.search(body)
        if not m or (max_items and max(len(keys), len(prefixes)) >= max_items):
            return (prefixes[:max_items], keys[:max_items]) if max_items else (prefixes, keys)
        token = m.group(1)


def _agencies():
    prefixes, _ = _list("raw-data/", "/")
    names = [p.split("/")[1] for p in prefixes]
    first = [a for a in FINANCE_FIRST if a in names]
    return first + [a for a in names if a not in first]


def _fetch_docket(agency, docket, out_dir, cap):
    n = 0
    for root in ("raw-data/%s/%s/text-%s/" % (agency, docket, docket), "derived-data/%s/%s/mirrulations/extracted_txt/" % (agency, docket)):
        _, keys = _list(root, max_items=cap)
        for key in keys:
            if key.endswith("/"):
                continue
            rel = key.split("/", 1)[1]  # drop raw-data/ or derived-data/ so both land under AGENCY/DOCKET/
            dest = out_dir / ("derived" if key.startswith("derived-data") else "raw") / rel
            if not dest.exists():
                http.download(BUCKET + key.replace(" ", "%20"), dest)
            n += 1
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = SAMPLE_FILES_PER_DOCKET if limit is not None else None
    dockets = files = 0
    for agency in _agencies():
        prefixes, _ = _list("raw-data/%s/" % agency, "/", max_items=None if limit is None else limit)
        for p in prefixes:
            if limit is not None and dockets >= limit:
                break
            docket = p.rstrip("/").split("/")[-1]
            files += _fetch_docket(agency, docket, out_dir, cap)
            dockets += 1
        if limit is not None and dockets >= limit:
            break
    return {"files": [], "records": files, "notes": "%d dockets, %d files" % (dockets, files)}
