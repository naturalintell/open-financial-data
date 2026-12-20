"""Fetch us-state-consumer-complaint-datasets: state regulator / attorney-general consumer complaint tables via Socrata SODA (keyless).

  data.ny.gov     h2wd-9xfe  NY DFS automobile insurer complaint rankings since 2009 (~2.6K rows)
  data.ct.gov     t64r-mt64  Connecticut Insurance Dept complaints, resolutions and recoveries (~93K rows)
  data.wa.gov     gpri-47xz  Washington Attorney General consumer complaints by business (~290K rows)
  data.oregon.gov 2ix7-8hwk  Oregon DOJ consumer complaints by respondent (~18K rows)
(Texas TDI complaint tables are covered by tx-tdi-insurance-open-data.)

fetch(out_dir, limit=None): limit=N -> first N rows per dataset; None -> everything, paged 50,000 at a time.
"""

import json
from pathlib import Path

from ofd import http

DATASETS = [
    ("data.ny.gov", "h2wd-9xfe", "ny_dfs_auto_insurer_complaint_rankings"),
    ("data.ct.gov", "t64r-mt64", "ct_cid_insurance_complaints"),
    ("data.wa.gov", "gpri-47xz", "wa_ag_consumer_complaints"),
    ("data.oregon.gov", "2ix7-8hwk", "or_doj_consumer_complaints"),
]
PAGE = 50000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, total = [], 0
    for host, ds, name in DATASETS:
        dest = out_dir / (name + ".jsonl")
        n = offset = 0
        with open(dest, "w", encoding="utf-8") as fh:
            while True:
                size = PAGE if not limit else min(PAGE, limit - n)
                rows = http.get_json(
                    "https://%s/resource/%s.json" % (host, ds), params={"$limit": size, "$offset": offset, "$order": ":id"}, timeout=180
                )
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += len(rows)
                offset += len(rows)
                if len(rows) < size or (limit and n >= limit):
                    break
        files.append(str(dest))
        total += n
    return {"files": files, "records": total, "notes": "rows across %d Socrata datasets" % len(DATASETS)}
