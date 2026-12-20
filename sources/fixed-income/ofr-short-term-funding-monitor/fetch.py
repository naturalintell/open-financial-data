"""Fetch ofr-short-term-funding-monitor: OFR Short-term Funding Monitor and Hedge Fund Monitor time series.

Keyless bulk endpoints at data.financialresearch.gov, one JSON document per dataset:
  /v1/series/dataset?dataset=<nypd|mmf|repo|fnyr|tyld>     Short-term Funding Monitor (STFM)
  /hf/v1/series/dataset?dataset=<fpf|tff|ficc|scoos>       Hedge Fund Monitor (HFM)
plus /v1/metadata/mnemonics?dataset=... (series names). The server returns gzip; it is decompressed here.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N datasets (N=3 is repo, tyld, fnyr)
  limit=None -> all nine datasets (about 12 MB of JSON)
"""

import gzip
import json
from pathlib import Path

from ofd import http

BASE = "https://data.financialresearch.gov"
DATASETS = [
    ("repo", "/v1"),
    ("tyld", "/v1"),
    ("fnyr", "/v1"),
    ("mmf", "/v1"),
    ("nypd", "/v1"),
    ("fpf", "/hf/v1"),
    ("tff", "/hf/v1"),
    ("ficc", "/hf/v1"),
    ("scoos", "/hf/v1"),
]


def _body(url, params):
    raw = http.get(url, params=params).content
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs = DATASETS if limit is None else DATASETS[:limit]
    files, series = [], 0
    for name, prefix in jobs:
        data = _body(BASE + prefix + "/series/dataset", {"dataset": name})
        dest = out_dir / ("%s_%s_series.json" % (prefix.strip("/").replace("/", "-"), name))
        dest.write_bytes(data)
        meta = _body(BASE + prefix + "/metadata/mnemonics", {"dataset": name})
        mdest = out_dir / ("%s_%s_mnemonics.json" % (prefix.strip("/").replace("/", "-"), name))
        mdest.write_bytes(meta)
        files += [str(dest), str(mdest)]
        doc = json.loads(data)
        series += len(doc.get("timeseries", doc))
    return {"files": files, "records": series, "notes": "records = number of series across %d datasets" % len(jobs)}
