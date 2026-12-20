"""Fetch kiva-loan-snapshots: Kiva microfinance loans (borrower story, amount, sector, country, repayment terms, outcome).

Kiva's bulk snapshots (s3.kiva.org/snapshots/kiva_ds_*.zip, linked from kiva.org/build/data-snapshots) no longer resolve
(NXDOMAIN), so loans are read from Kiva's public GraphQL gateway (https://gateway.production.kiva.org/graphql, no key),
which exposes every loan by numeric id. Loans are requested in aliased batches of consecutive ids (the gateway caps query
complexity at 230, so about 7 loans per request) and written as JSON lines, one file per block of ids.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N consecutive loans from a recent id block
  limit=None -> every id from FIRST_ID to the newest id (~3.5M ids, ~500k requests; resumable per block of 910 ids)
"""

import json
from pathlib import Path

from ofd import http

URL = "https://gateway.production.kiva.org/graphql"
FIELDS = (
    "id name status loanAmount paidAmount use description disbursalDate raisedDate "
    "lenderRepaymentTerm repaymentInterval borrowerCount gender delinquent defaultedDate "
    "originalLanguage{name} activity{name} sector{name} geocode{country{isoCode} city} lenders{totalCount} tags"
)
BATCH = 7
BLOCK = 910
FIRST_ID = 1
SAMPLE_START = 3_000_000  # an id range with recent, mostly complete loans


def _batch(ids):
    q = "{ lend { " + " ".join("l%d: loan(id:%d){%s}" % (i, i, FIELDS) for i in ids) + " } }"
    r = http.request(URL, method="POST", json_body={"query": q}, timeout=120).json()
    if r.get("errors") and not r.get("data"):
        raise http.FetchError("Kiva GraphQL error: %s" % str(r["errors"][0])[:200], 200, URL)
    return [v for v in (r.get("data") or {}).get("lend", {}).values() if v]


def _newest_id():
    """Probe upward for the newest id that exists (ids are dense, so a coarse probe is enough)."""
    lo, hi = SAMPLE_START, 20_000_000
    while hi - lo > 1000:
        mid = (lo + hi) // 2
        if _batch([mid + k for k in range(5)]):
            lo = mid
        else:
            hi = mid
    return lo + 1000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    if limit:
        start, stop = SAMPLE_START, SAMPLE_START + limit
    else:
        start, stop = FIRST_ID, _newest_id()
    for blk in range(start, stop, BLOCK):
        dest = out_dir / ("loans_%08d.jsonl" % blk)
        top = min(blk + BLOCK, stop)
        if dest.exists() and dest.stat().st_size:
            files.append(str(dest))
            continue
        rows = []
        for i in range(blk, top, BATCH):
            rows.extend(_batch(range(i, min(i + BATCH, top))))
        with open(dest, "w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        files.append(str(dest))
        n += len(rows)
    return {"files": files[:25], "records": n, "notes": "%d loans from ids %d-%d" % (n, start, stop)}
