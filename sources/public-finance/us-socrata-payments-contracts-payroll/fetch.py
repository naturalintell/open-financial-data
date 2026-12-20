"""Fetch us-socrata-payments-contracts-payroll: more US state and city payment ledgers, contract registers and payroll (Socrata).

A curated set of the largest "open checkbook" style datasets on Socrata portals (SODA API, keyless; an app token
only raises the rate limit). Each is a transaction-level record of public money: vendor payments, contract
awards, procurement reports, employee compensation.
  Chicago      Payments, Contracts                    data.cityofchicago.org      s4vu-giwb, rsxa-ify5
  Connecticut  Open Expenditures ledger (current, archive)  data.ct.gov           ajdm-rvz7, avfh-2eg7
  Dallas       Vendor payments FY2019-                www.dallasopendata.com      x5ih-idh7
  Cook County  Check register                         datacatalog.cookcountyil.gov 4h27-5s9x
  NYC          Citywide payroll, City Record notices  data.cityofnewyork.us       k397-673e, dg92-zbpx
  Montgomery Co. MD  County spending                  data.montgomerycountymd.gov vpf9-6irq
  New York State  Procurement reports (state authorities, local authorities)  data.ny.gov  ehig-g5x3, 8w5p-k45m
  Vermont      Vendor payments                        data.vermont.gov            786x-sbp3
  College Station TX  Open checkbook                  data.cstx.gov               y2v6-fvti
  New Jersey   YourMoney agency purchasing            data.nj.gov                 ubnu-tqu7
Los Angeles, Delaware, Austin and Kansas City checkbooks are in us-open-checkbooks-socrata and are not repeated here.
Row counts are read live with $select=count(*). Files are CSV pages of 50,000 rows ordered by :id.

  limit=N    -> sample mode: the first N rows of every dataset (one request each)
  limit=None -> every row of every dataset in 50,000-row pages, resumable (existing pages skipped).
                About 31 million rows; run per dataset (see DATASETS) if time-boxed.
"""

import json
from pathlib import Path

from ofd import http

DATASETS = [
    ("data.cityofchicago.org", "s4vu-giwb", "chicago-payments"),
    ("data.cityofchicago.org", "rsxa-ify5", "chicago-contracts"),
    ("data.ct.gov", "ajdm-rvz7", "ct-expenditures-current"),
    ("data.ct.gov", "avfh-2eg7", "ct-expenditures-archive"),
    ("www.dallasopendata.com", "x5ih-idh7", "dallas-vendor-payments"),
    ("datacatalog.cookcountyil.gov", "4h27-5s9x", "cook-county-check-register"),
    ("data.cityofnewyork.us", "k397-673e", "nyc-citywide-payroll"),
    ("data.cityofnewyork.us", "dg92-zbpx", "nyc-city-record"),
    ("data.montgomerycountymd.gov", "vpf9-6irq", "montgomery-county-md-spending"),
    ("data.ny.gov", "ehig-g5x3", "ny-state-authority-procurement"),
    ("data.ny.gov", "8w5p-k45m", "ny-local-authority-procurement"),
    ("data.vermont.gov", "786x-sbp3", "vermont-vendor-payments"),
    ("data.cstx.gov", "y2v6-fvti", "college-station-checkbook"),
    ("data.nj.gov", "ubnu-tqu7", "nj-agency-purchasing"),
]
PAGE = 50000


def _count(domain, ds):
    r = http.get_json("https://%s/resource/%s.json" % (domain, ds), params={"$select": "count(*)"})
    return int(r[0]["count"])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, counts = [], 0, {}
    for domain, ds, slug in DATASETS:
        total = _count(domain, ds)
        counts[slug] = total
        n = min(total, limit) if limit is not None else total
        base = "https://%s/resource/%s.csv" % (domain, ds)
        off, part = 0, 0
        while off < n:
            take = min(PAGE, n - off)
            dest = out_dir / slug / ("part-%05d.csv" % part)
            if limit is not None or not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                data = http.get(base, params={"$limit": take, "$offset": off, "$order": ":id"}, timeout=180).content
                dest.write_bytes(data)
            files.append(str(dest))
            off += take
            part += 1
        rows += n
    (out_dir / "row_counts.json").write_text(json.dumps(counts, indent=1))
    files.append(str(out_dir / "row_counts.json"))
    return {
        "files": files,
        "records": rows if limit is not None else sum(counts.values()),
        "notes": "%d datasets, live row counts in row_counts.json" % len(DATASETS),
    }
