"""Fetch eu-funding-tenders-opportunities: EU Funding & Tenders Portal call and topic reference data (grantsTenders.json).

https://ec.europa.eu/info/funding-tenders/opportunities/data/referenceData/grantsTenders.json (about 131 MB, daily) holds
fundingData.GrantTenderObj[]: every call-for-proposals topic and tender since 2014 (Horizon 2020, Horizon Europe incl. EIC
Accelerator and Pathfinder, Digital Europe, LIFE, Erasmus+, CEF, Innovation Fund, ...): identifier, title, call, framework
programme, deadlines, status, budget per topic, description text, destination, keywords. It is the funding-side counterpart
of CORDIS (which lists the awarded projects).

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N*30 KB of the file (HTTP Range), saved truncated as grantsTenders_head.json
  limit=None -> the whole file (resumable download)
"""

from pathlib import Path

from ofd import http

URL = "https://ec.europa.eu/info/funding-tenders/opportunities/data/referenceData/grantsTenders.json"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        dest = out_dir / "grantsTenders_head.json"
        http.download(URL, dest, max_bytes=limit * 30000, resume=False)
        n = dest.read_bytes().count(b'"ccm2Id"')
        return {"files": [str(dest)], "records": n, "notes": "head of grantsTenders.json (truncated mid-record)"}
    dest = out_dir / "grantsTenders.json"
    if not dest.exists():
        http.download(URL, dest, timeout=300)
    return {"files": [str(dest)], "records": 0, "notes": "full file"}
