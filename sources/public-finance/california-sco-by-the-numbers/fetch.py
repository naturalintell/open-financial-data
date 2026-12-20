"""Fetch california-sco-by-the-numbers: California State Controller "By The Numbers" local-government finance.

One record = one row of a Financial Transactions Report (FTR) table: revenues and expenditures by account
for every California city, county, special district, transit operator, road and street fund and
transportation planning agency, plus property-tax levies and allocations, public retirement-system
additions and deductions, CalPERS contracting-agency funding positions and pension / OPEB liabilities.
About 100 Socrata datasets and ~8.1M rows (2002 to present) on bythenumbers.sco.ca.gov.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N rows in total, taken from the first 4 datasets (largest first)
  limit=None -> every dataset, every row, paged 50,000 at a time as CSV (resumable per dataset)
"""

import csv
import io
import json
from pathlib import Path

from ofd import http

DOMAIN = "bythenumbers.sco.ca.gov"
CATALOG = "https://api.us.socrata.com/api/catalog/v1"
PAGE = 50000


def _count(ds):
    """Row count of one dataset, or None when the count request fails (the dataset is then paged until empty)."""
    try:
        return int(http.get_json("https://%s/resource/%s.json" % (DOMAIN, ds), params={"$select": "count(*)"})[0]["count"])
    except Exception:
        return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cat = http.get_json(CATALOG, params={"domains": DOMAIN, "only": "datasets", "limit": 500})
    results = cat.get("results", [])
    if limit is not None:
        results = results[:12]  # sample: count rows of the first 12 catalogue entries only (a count request is ~2 s)
    items = []
    for r in results:
        res = r["resource"]
        items.append(
            {
                "id": res["id"],
                "name": res["name"],
                "columns": res.get("columns_name"),
                "updated_at": res.get("updatedAt"),
                "rows": _count(res["id"]),
                "link": r.get("link"),
            }
        )
    items.sort(key=lambda x: -(x["rows"] or 0))
    (out_dir / "datasets.json").write_text(json.dumps(items, indent=1, ensure_ascii=False), encoding="utf-8")
    files, total_rows = [str(out_dir / "datasets.json")], 0
    chosen = items[:4] if limit is not None else items
    per_ds = None if limit is None else max(1, limit // 4)
    for it in chosen:
        dest = out_dir / ("%s.csv" % it["id"])
        want = it["rows"] if it["rows"] is not None else 10**9  # unknown count: page until the server returns nothing
        if per_ds is not None:
            want = min(per_ds, want)
        if dest.exists() and limit is None:
            files.append(str(dest))
            total_rows += it["rows"] or 0
            continue
        offset, written = 0, 0
        with open(dest.with_name(dest.name + ".tmp"), "w", encoding="utf-8", newline="") as fh:
            while offset < want:
                size = min(PAGE, want - offset)
                text = http.get_text(
                    "https://%s/resource/%s.csv" % (DOMAIN, it["id"]), params={"$limit": size, "$offset": offset, "$order": ":id"}
                )
                nrows = sum(1 for _ in csv.reader(io.StringIO(text))) - 1  # quoted fields may contain newlines
                if nrows <= 0:
                    break
                body = text if offset == 0 else text.split("\n", 1)[1] if "\n" in text else ""  # drop repeated header line
                fh.write(body)
                if not body.endswith("\n"):
                    fh.write("\n")
                offset += nrows
                written += nrows
        dest.with_name(dest.name + ".tmp").replace(dest)
        files.append(str(dest))
        total_rows += written
    return {
        "files": files,
        "records": total_rows,
        "notes": "%d datasets listed, %d rows counted across them" % (len(items), sum(i["rows"] or 0 for i in items)),
    }
