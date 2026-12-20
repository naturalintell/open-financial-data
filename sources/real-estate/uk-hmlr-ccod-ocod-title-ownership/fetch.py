"""Fetch uk-hmlr-ccod-ocod-title-ownership: HM Land Registry CCOD (UK companies that own property in England and Wales) and OCOD
(overseas companies that own property).

Both are monthly CSV files served by the "Use land and property data" service
(https://use-land-property-data.service.gov.uk/). Access needs a free account, acceptance of each dataset licence and an API key
(a human step, see manual_setup). Documented API:
  GET https://use-land-property-data.service.gov.uk/api/v1/datasets/<ccod|ocod>            (header Authorization: <API key>)
      -> {"success": true, "result": {"resources": [{"file_name": ..., "download_url": ...}, ...]}}
  GET https://use-land-property-data.service.gov.uk/api/v1/datasets/<name>/<file_name>     -> {"result": {"download_url": ...}}
The result file is a zip with one CSV (title number, tenure, address, company name, company registration number, proprietor
category, date proprietor added, price paid). This fetcher could not be run on the build machine without a key; it follows the
service's published API documentation.
  limit=N    -> sample mode: the newest CCOD zip only (read through HTTP Range, first N CSV rows) and the same for OCOD
  limit=None -> the newest full zip of each dataset, plus the dataset's listing JSON
"""

import json
from pathlib import Path

from ofd import config, http

BASE = "https://use-land-property-data.service.gov.uk/api/v1/datasets/"
DATASETS = ["ccod", "ocod"]


def fetch(out_dir, limit=None):
    key = config.require(
        "HMLR_API_KEY",
        "Free account and API key: https://use-land-property-data.service.gov.uk/ (see manual_setup)",
    )
    headers = {"Authorization": key}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for name in DATASETS:
        listing = http.get_json(BASE + name, headers=headers, timeout=60)
        (out_dir / (name + "_listing.json")).write_text(json.dumps(listing), encoding="utf-8")
        resources = (listing.get("result") or {}).get("resources") or []
        zips = [r for r in resources if str(r.get("file_name", "")).lower().endswith(".zip")]
        if not zips:
            raise http.FetchError("no zip resource listed for dataset %s" % name, None, BASE + name)
        full = [r for r in zips if "FULL" in str(r["file_name"]).upper()] or zips  # skip COU (change-only) files
        newest = sorted(full, key=lambda r: r["file_name"])[-1]
        link = http.get_json(BASE + "%s/%s" % (name, newest["file_name"]), headers=headers, timeout=60)
        url = (link.get("result") or {}).get("download_url")
        if not url:
            raise http.FetchError("no download_url for %s" % newest["file_name"], None, BASE + name)
        if limit is None:
            dest = out_dir / newest["file_name"]
            if not dest.exists():
                http.download(url, dest, timeout=600, retries=4)
            files.append(str(dest))
        else:
            z = http.open_remote_zip(url)
            member = [m for m in z.namelist() if m.lower().endswith(".csv")][0]
            dest = out_dir / (name + ".sample.csv")
            n = 0
            with z.open(member) as src, open(dest, "wb") as out:
                for line in src:
                    out.write(line)
                    n += 1
                    if n > limit:
                        break
            files.append(str(dest))
            records += max(n - 1, 0)
    return {"files": files, "records": records, "notes": "newest monthly file of ccod and ocod"}
