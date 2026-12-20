"""Fetch colombia-sfc-credit-portfolio-and-inclusion: Colombia SFC and Finagro credit portfolio, municipal balances, card statistics, financial inclusion and agricultural credit.

Socrata open-data datasets on datos.gov.co (u2wk-tfe3 municipal deposits and loans, rvii-eis8 portfolio by product, h2jg-r3zg cards, 7jfv-7spn vintage approvals, ptgf-ywrb inclusion, dugh-vkir ICETEX portfolio, jjvv-55ck and w3uf-w9ey Finagro).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows (CSV) of every dataset listed in DATASETS
  limit=None -> every row of every dataset, keyset-paged on the Socrata row id (:id) in 250000-row CSV chunks (resumable: finished chunks are skipped; the :id column is appended to each row)
"""

import csv
import io
from pathlib import Path

from ofd import http

HOST = "https://www.datos.gov.co"
PAGE = 250000
# dataset id -> short file prefix
DATASETS = {
    "u2wk-tfe3": "municipal_balances",
    "rvii-eis8": "portfolio_by_product",
    "h2jg-r3zg": "cards",
    "7jfv-7spn": "vintages",
    "ptgf-ywrb": "inclusion",
    "dugh-vkir": "icetex_portfolio",
    "jjvv-55ck": "finagro_disbursements",
    "w3uf-w9ey": "finagro_placements",
}


def _count(ds):
    return int(http.get_json("%s/resource/%s.json" % (HOST, ds), params={"$select": "count(*)"})[0]["count"])


def _last_id(text):
    """The :id of the last row of a CSV page (it is the last column)."""
    rows = list(csv.reader(io.StringIO(text)))
    return rows[-1][-1] if len(rows) > 1 else None


def fetch(out_dir, limit=None):
    """Keyset paging on Socrata's row id (:id > last seen). Offset paging gets very slow on the 100M-row history
    (about two minutes for 1,000 rows at offset 100M); the keyset query takes seconds at any depth."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for ds, prefix in DATASETS.items():
        total = _count(ds)
        want = min(limit, total) if limit else total
        offset, last = 0, None
        while offset < want:
            n = min(PAGE, want - offset)
            dest = out_dir / ("%s_%s_%09d.csv" % (prefix, ds, offset))
            if dest.exists() and dest.stat().st_size:
                text = dest.read_text(encoding="utf-8")
            else:
                params = {"$select": "*,:id", "$order": ":id", "$limit": n}
                if last:
                    params["$where"] = ":id > '%s'" % last
                r = http.get("%s/resource/%s.csv" % (HOST, ds), params=params, timeout=600)
                if r.content[:1] in (b"{", b"<"):
                    raise http.FetchError("Socrata did not return CSV for %s" % ds, r.status, ds)
                text = r.content.decode("utf-8")
                if not text.strip():
                    break
                dest.write_bytes(r.content)
            files.append(str(dest))
            last = _last_id(text)
            page_rows = max(len(list(csv.reader(io.StringIO(text)))) - 1, 0)
            if not last or page_rows == 0:
                break
            rows += page_rows
            offset += page_rows
    return {"files": files[:25], "records": rows, "notes": "%d datasets, %d rows fetched" % (len(DATASETS), rows)}
