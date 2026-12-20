"""Fetch bank-of-canada-valet-yields: Bank of Canada Valet API groups about government debt and money markets.

Valet (https://www.bankofcanada.ca/valet) is keyless JSON/CSV. The group catalogue lists ~2,650
groups; this fetcher keeps the fixed-income ones: Government of Canada bond and T-bill auctions
(AUC_*), benchmark/marketable/all bond yields (bond_yields_*), Corporate Bond Purchase Program
transaction data (CBPP_*), CORRA, Canada Mortgage Bond, and any group whose key mentions
yield/repo/bond/tbill/treasury/swap/term_.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N selected groups (alphabetical), observations as JSON
  limit=None -> every selected group's full history (resumable, one file per group)
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.bankofcanada.ca/valet"
KEEP = re.compile(r"^(AUC_|bond_yields|CBPP|CORRA|CANADA_MORTGAGE_BOND)|yield|repo|bond|tbill|t_bill|treasury|swap|^TERM_|^GOC", re.I)
SKIP = re.compile(r"^(AR_|BOS_|CES_|BOC_CLIMATE|CSCE_|C5_|SLOS_|MPR_|FSR_)", re.I)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "groups").mkdir(parents=True, exist_ok=True)
    groups = http.get_json(BASE + "/lists/groups/json")["groups"]
    (out_dir / "groups_catalogue.json").write_text(json.dumps(groups, ensure_ascii=False), encoding="utf-8")
    selected = sorted(k for k in groups if KEEP.search(k) and not SKIP.search(k))
    if limit is not None:
        selected = selected[:limit]
    files, rows = [str(out_dir / "groups_catalogue.json")], 0
    for key in selected:
        dest = out_dir / "groups" / (key + ".json")
        if not dest.exists():
            try:
                body = http.get(BASE + "/observations/group/%s/json" % key).content
            except http.FetchError as e:
                if e.status in (400, 404):
                    continue
                raise
            dest.write_bytes(body)
        files.append(str(dest))
        try:
            rows += len(json.loads(dest.read_bytes()).get("observations", []))
        except ValueError:
            pass
    return {
        "files": files,
        "records": rows,
        "notes": "%d groups selected of %d in the catalogue; records = observation rows" % (len(selected), len(groups)),
    }
