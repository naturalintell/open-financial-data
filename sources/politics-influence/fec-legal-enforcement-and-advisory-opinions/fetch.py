"""Fetch fec-legal-enforcement-and-advisory-opinions: FEC legal resources (OpenFEC /legal/search/ plus the PDFs it links).

Case types: murs (Matters Under Review, ~7,670); the API pages with from_hit (Elasticsearch style), not offset, adrs (Alternative Dispute Resolution, ~1,090), admin_fines
(Administrative Fines, ~4,470), advisory_opinions (~2,100), plus statutes and regulations. Each record carries
metadata (respondents, dispositions, commission votes, subjects) and a list of documents; every document is a PDF
under https://www.fec.gov/files/legal/<type>/<no>/<file>.pdf (first general counsel's reports, conciliation agreements,
statements of reasons, certifications).

Needs a free api.data.gov key in FEC_API_KEY (DEMO_KEY allows only a handful of calls an hour).

NOTE: written from the OpenFEC documentation and a few early live calls with DEMO_KEY; the key limit was exhausted
before the PDF-listing path could be re-tested, so the status is needs_setup.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N MURs (newest first) with all their PDFs
  limit=None -> every record of every case type and every linked PDF (resumable: existing files are skipped)
"""

import json
from pathlib import Path

from ofd import config, http

API = "https://api.open.fec.gov/v1/legal/search/"
TYPES = {"murs": "murs", "adrs": "adrs", "admin_fines": "admin_fines", "advisory_opinions": "advisory_opinions"}
PAGE = 100


def _abs(url):
    if url.startswith("http"):
        return url
    return "https://www.fec.gov" + (url if url.startswith("/") else "/" + url)


def fetch(out_dir, limit=None):
    key = config.require("FEC_API_KEY", "Free key: https://api.data.gov/signup/ (see manual_setup.steps).")
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    files, nrec, npdf = [], 0, 0
    for name, field in list(TYPES.items())[:1] if limit is not None else TYPES.items():
        meta = out_dir / (name + ".jsonl")
        offset, got = 0, 0
        with meta.open("w", encoding="utf-8") as fh:
            while limit is None or got < limit:
                data = http.get_json(API, params={"api_key": key, "type": name, "hits_returned": PAGE, "from_hit": offset})
                rows = data.get(field) or []
                if not rows:
                    break
                for r in rows:
                    if limit is not None and got >= limit:
                        break
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                    got += 1
                    for doc in r.get("documents") or []:
                        url = doc.get("url")
                        if not url:
                            continue
                        dest = out_dir / "pdf" / (name + "__" + url.rstrip("/").split("/files/legal/")[-1].replace("/", "__"))
                        if not dest.exists():
                            try:
                                http.download(_abs(url), dest, retries=2)
                            except http.FetchError as e:
                                if e.status in (403, 404):
                                    continue
                                raise
                        npdf += 1
                        files.append(str(dest))
                offset += PAGE
        files.insert(0, str(meta))
        nrec += got
    return {"files": files[:30], "records": nrec, "notes": "%d records, %d PDFs" % (nrec, npdf)}
