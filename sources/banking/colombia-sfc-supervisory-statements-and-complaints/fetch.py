"""Fetch colombia-sfc-supervisory-statements-and-complaints: Superintendencia Financiera de Colombia (SFC) datasets on the datos.gov.co Socrata portal.

Datasets (Socrata four-by-four ids; row counts measured with $select=count(*)):
  mxk5-ce6w  CUIF: supervisory financial statements by entity, account and currency   4.2M rows
  hjqv-fp48 / y8u7-q37x  consumer complaints lodged against supervised entities        1.3M / 3.8M rows
  gpzw-wmxd / uawh-cjvi  voluntary and mandatory pension and severance funds           1.7M / 100k rows
  r3d5-pipz  balance sheets of public entities supervised by SFC                       0.94M rows
  32sa-8pi3  TRM official COP/USD exchange rate                                        8.4k rows
  yn23-73dm  query statistics; ykcc-99ts reserve requirement (encaje); aqyn-krsd mandatory investments;
  sr9n-792w  register of supervised entities.
Credit interest-rate, portfolio and card datasets (w9zh-vetq, qzsc-9esp, yvb2-ppaa, rvii-eis8, u2wk-tfe3, h2jg-r3zg, pare-7x5i)
belong to colombia-sfc-credit-interest-rates and colombia-sfc-credit-portfolio-and-inclusion and are not fetched here.
API: https://www.datos.gov.co/resource/<id>.csv?$limit=N&$offset=K ; full export https://www.datos.gov.co/api/views/<id>/rows.csv?accessType=DOWNLOAD

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows (CSV) of eight of the datasets (the three smallest-value ones are left out of the sample only to stay under 2 minutes)
  limit=None -> every dataset's full CSV export streamed to disk; resumable (existing files skipped)
"""

import json
from pathlib import Path

from ofd import http

DATASETS = [
    "mxk5-ce6w",
    "32sa-8pi3",
    "sr9n-792w",
    "aqyn-krsd",
    "ykcc-99ts",
    "yn23-73dm",
    "hjqv-fp48",
    "y8u7-q37x",
    "gpzw-wmxd",
    "uawh-cjvi",
    "r3d5-pipz",
]
SAMPLE = ["mxk5-ce6w", "32sa-8pi3", "hjqv-fp48", "y8u7-q37x", "gpzw-wmxd", "r3d5-pipz", "ykcc-99ts", "sr9n-792w"]
HOST = "https://www.datos.gov.co/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for ds in SAMPLE if limit is not None else DATASETS:
        meta = http.get_json(HOST + "api/views/%s.json" % ds)
        (out_dir / (ds + ".meta.json")).write_text(
            json.dumps(
                {k: meta.get(k) for k in ("id", "name", "description", "attribution", "rowsUpdatedAt", "columns")}, ensure_ascii=False
            )
        )
        files.append(str(out_dir / (ds + ".meta.json")))
        dest = out_dir / (ds + ".csv")
        if limit is not None:
            raw = http.get(HOST + "resource/%s.csv" % ds, params={"$limit": limit, "$order": ":id"}, timeout=180).content
            dest.write_bytes(raw)
            n += max(raw.count(b"\n") - 1, 0)
        elif not dest.exists():
            http.download(HOST + "api/views/%s/rows.csv?accessType=DOWNLOAD" % ds, dest)
        files.append(str(dest))
    return {"files": files, "records": n, "notes": "Socrata CSV; metadata JSON alongside"}
