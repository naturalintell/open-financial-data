"""Fetch cms-open-payments-general: CMS Open Payments general payments (drug and device maker payments to physicians and teaching hospitals).

One CSV per program year on download.cms.gov (the openpaymentsdata.cms.gov portal and its API sit behind a bot wall that
rejects non-browser clients, so this fetcher uses the plain bulk-file host only). The file names carry the publication stamp
of the last refresh, P06302026_06032026 at the time of writing; PUBLISH_STAMPS lists stamps to try so a refresh only needs a new entry.
Program years before 2019 are published under older stamps and are not covered here (see leads).

  limit=N    -> sample mode: the first N MB of the newest program year's CSV (http.download with max_bytes)
  limit=None -> every program year 2019-2025 in full, resumable (complete files skipped, http.download resumes .part files)
"""

from pathlib import Path

from ofd import http

BASE = "https://download.cms.gov/openpayments/PGYR{y}_{s}/OP_DTL_GNRL_PGYR{y}_{s}.csv"
PUBLISH_STAMPS = ["P06302026_06032026"]
YEARS = list(range(2019, 2026))


def _url(year):
    last = None
    for stamp in PUBLISH_STAMPS:
        url = BASE.format(y=year, s=stamp)
        try:
            http.get(url, max_bytes=1)
            return url
        except http.FetchError as e:
            last = e
    raise last


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    years = YEARS[-1:] if limit is not None else YEARS
    for y in years:
        url = _url(y)
        if limit is not None:
            dest = out_dir / ("OP_DTL_GNRL_PGYR%d.sample.csv" % y)
            http.download(url, dest, max_bytes=max(1, limit) * 1_000_000, timeout=300)
        else:
            dest = out_dir / url.rsplit("/", 1)[1]
            if not dest.exists():
                http.download(url, dest, timeout=900, retries=6)
        files.append(str(dest))
        with open(dest, "rb") as fh:
            records += sum(chunk.count(b"\n") for chunk in iter(lambda: fh.read(1 << 24), b""))
    return {
        "files": files,
        "records": records,
        "notes": "newline count; some quoted fields contain line breaks so it slightly overstates rows",
    }
