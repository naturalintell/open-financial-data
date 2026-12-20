"""Fetch public-plans-database: Public Plans Data (Boston College CRR) API, every dataset.

Keyless API at https://publicplansdata.org/api/ (docs: /public-plans-database/api/).
  q=ListDataSets, q=ListVariables  -> catalogue + codebook
  q=QDataSet&dataset=<table_name>  -> one CSV per dataset (plan basics, funding, investment returns,
                                      asset allocation, membership, actuarial costs, plan provisions, ...)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: every dataset, restricted to plans with ppd_id 1..N (filterppdid)
  limit=None -> every dataset, all plans, all fiscal years 2001-present
"""

import csv
import io
from pathlib import Path

from ofd import http

API = "https://publicplansdata.org/api/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    ds_text = http.get_text(API, params={"q": "ListDataSets", "format": "csv"})
    (out_dir / "_datasets.csv").write_text(ds_text, encoding="utf-8")
    files.append(str(out_dir / "_datasets.csv"))
    vars_text = http.get_text(API, params={"q": "ListVariables", "format": "csv"})
    (out_dir / "_variables.csv").write_text(vars_text, encoding="utf-8")
    files.append(str(out_dir / "_variables.csv"))
    datasets = [r["table_name"] for r in csv.DictReader(io.StringIO(ds_text))]
    params_extra = {"filterppdid": ",".join(str(i) for i in range(1, limit + 1))} if limit else {}
    for name in datasets:
        dest = out_dir / ("%s.csv" % name)
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        params = {"q": "QDataSet", "dataset": name, "format": "csv"}
        params.update(params_extra)
        text = http.get_text(API, params=params, timeout=180)
        if not text.strip() or text.startswith('"Error"') or text.startswith("Error"):
            continue  # dataset not exposed
        dest.write_text(text, encoding="utf-8")
        rows += max(text.count("\n") - 1, 0)
        files.append(str(dest))
    return {"files": files[:20], "records": rows, "notes": "%d datasets" % len(datasets)}
