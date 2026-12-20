"""Fetch singapore-hdb-resale-flat-prices: every registered resale transaction of HDB public housing flats, 1990 to present.

data.gov.sg collection 189 holds five CSV datasets (1990-1999, 2000-Feb 2012, Mar 2012-Dec 2014, Jan 2015-Dec 2016,
Jan 2017 onwards). The public download endpoint returns a short-lived pre-signed S3 URL per dataset:
  GET https://api-open.data.gov.sg/v1/public/api/datasets/<id>/poll-download  -> {"data": {"url": ...}}
  limit=N    -> sample mode: first N rows (via the first max_bytes of each CSV, cut at a line boundary)
  limit=None -> the five full CSVs (about 84 MB in total)
"""

from pathlib import Path

from ofd import http

API = "https://api-open.data.gov.sg/v1/public/api/datasets/%s/poll-download"
DATASETS = {
    "resale_1990_1999": "d_ebc5ab87086db484f88045b47411ebc5",
    "resale_2000_feb2012": "d_43f493c6c50d54243cc1eab0df142d6a",
    "resale_mar2012_2014": "d_2d5ff9ea31397b66239f245f57751537",
    "resale_2015_2016": "d_ea9ed51da2787afaf8e51f827c304208",
    "resale_2017_onwards": "d_8b84c4ee58e3cfc0ece0d773c8ca6abc",
}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for name, ds in DATASETS.items():
        dest = out_dir / (name + ".csv")
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        meta = http.get_json(API % ds, timeout=60, retries=5)
        url = (meta.get("data") or {}).get("url")
        if not url:
            raise http.FetchError("no download url for %s: %r" % (ds, meta), None, API % ds)
        if limit is None:
            http.download(url, dest, timeout=300, retries=4)
            n = sum(1 for _ in open(dest, "rb")) - 1
        else:
            # about 110 bytes per row; ask for a little more than needed then trim to limit rows
            r = http.get(url, max_bytes=max(2048, limit * 160))
            lines = r.content.split(b"\n")[: limit + 1]
            dest.write_bytes(b"\n".join(lines) + b"\n")
            n = len(lines) - 1
        files.append(str(dest))
        records += n
    return {"files": files, "records": records, "notes": "%d datasets" % len(DATASETS)}
