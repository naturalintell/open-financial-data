"""Fetch arxiv-qfin-econ: arXiv Quantitative Finance (q-fin) and Economics (econ) papers.

Two layers, both from arXiv's own official interfaces:
  oai/<set>-NNNN.xml   OAI-PMH ListRecords pages (metadata=arXiv format: title, authors, abstract,
                       categories, DOI, journal-ref, licence) for sets "q-fin" and "econ"
  pdf/<id>.pdf         full-text PDF of every paper (arxiv.org/pdf/<id>), resumable

fetch(out_dir, limit=None)
  limit=N  -> sample: first N records of the q-fin set (one OAI page = up to 1300 records is
              requested but we stop writing after the page that crosses N) and the first
              min(3, N) PDFs.
  limit=None -> both sets to the end, then every PDF (3 s between requests, as arXiv asks).
Resumable: finished OAI pages and PDFs are skipped; the resumption token is kept in oai/<set>.token.
Bulk alternative for full text at scale: s3://arxiv (requester pays) - see source.json.
"""

import re
from pathlib import Path

from ofd import http

http.set_min_interval("arxiv.org", 3.0)  # arXiv API terms: one request every 3 seconds
OAI = "https://oaipmh.arxiv.org/oai"
SETS = ["q-fin", "econ"]
ID_RE = re.compile(r"<identifier>oai:arXiv\.org:([^<]+)</identifier>")


def _oai_pages(out_dir, setspec, limit):
    d = out_dir / "oai"
    d.mkdir(parents=True, exist_ok=True)
    tokfile = d / (setspec + ".token")
    n_pages = records = 0
    ids = []
    token = tokfile.read_text().strip() if tokfile.exists() else None
    page = len(list(d.glob(setspec + "-*.xml")))
    while True:
        if token == "DONE":
            break
        params = (
            {"verb": "ListRecords", "resumptionToken": token}
            if token
            else {"verb": "ListRecords", "metadataPrefix": "arXiv", "set": setspec}
        )
        text = http.get_text(OAI, params=params, timeout=120)
        if "<error" in text and "<record>" not in text:
            if 'code="noRecordsMatch"' in text:
                break
            raise http.FetchError("OAI error: " + text[:300])
        (d / ("%s-%04d.xml" % (setspec, page))).write_text(text, encoding="utf-8")
        page += 1
        n_pages += 1
        found = ID_RE.findall(text)
        records += len(found)
        ids += found
        m = re.search(r"<resumptionToken[^>]*>([^<]+)</resumptionToken>", text)
        token = m.group(1) if m else "DONE"
        tokfile.write_text(token)
        if limit is not None and records >= limit:
            break
    return records, ids


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    total = 0
    ids = []
    for s in SETS if limit is None else SETS[:1]:
        n, got = _oai_pages(out_dir, s, limit)
        total += n
        ids += got
    # full text
    if limit is None:  # resume: collect ids from saved pages
        ids = []
        for p in sorted((out_dir / "oai").glob("*.xml")):
            ids += ID_RE.findall(p.read_text(encoding="utf-8"))
    pdf_dir = out_dir / "pdf"
    pdf_dir.mkdir(exist_ok=True)
    want = ids if limit is None else ids[: min(3, limit)]
    got_pdf = 0
    for i in dict.fromkeys(want):
        dest = pdf_dir / (i.replace("/", "_") + ".pdf")
        if dest.exists():
            continue
        try:
            http.download("https://arxiv.org/pdf/" + i, dest, timeout=180)
            got_pdf += 1
        except http.FetchError as e:
            if e.status not in (404, 403):
                raise
    return {
        "files": [str(p) for p in sorted((out_dir / "oai").glob("*.xml"))[:20]],
        "records": total,
        "notes": "%d metadata records, %d PDFs downloaded this run" % (total, got_pdf),
    }
