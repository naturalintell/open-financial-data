"""Fetch dtcc-sdr-public-dissemination: DTCC Data Repository public price dissemination (PPD) of swap trades.

DTCC's SDR publishes, under CFTC Part 43 and SEC Reg SBSR, every swap transaction's price-forming
data: one CSV row per dissemination event (new trade, amendment, cancellation) across rates, credit,
equity, FX and commodity swaps (CFTC) and credit, equity and rate security-based swaps (SEC), plus
Canadian rows ("CA"). Files are public zips on a keyless S3 bucket; the dashboard JSON lists the
latest year, older days are reachable by name.

  index   https://kgc0418-tdw-data-0.s3.amazonaws.com/dashboard/Cumulative.json   (end-of-day files, last 365 days)
  daily   https://kgc0418-tdw-data-0.s3.amazonaws.com/{cftc|sec|ca}/eod/{REG}_CUMULATIVE_{CLASS}_{YYYY}_{MM}_{DD}.zip
  slices  https://kgc0418-tdw-data-0.s3.amazonaws.com/dashboard/Slice.json            (5-minute intraday files, not fetched here)

The bucket name is re-resolvable from https://pddata.dtcc.com/ppd/api/general/bucketname.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: for each of the 11 regulator/asset-class feeds, the newest end-of-day file,
                first N CSV rows only, read through HTTP Range requests (nothing is downloaded whole)
  limit=None -> every daily zip from the feed's start date (2024-12-04) to today for all feeds, saved as-is (resumable;
                days with no file are skipped). About 100 GB zipped: see source.json.
"""

import datetime as dt
import io
import re
from pathlib import Path

from ofd import http

BUCKET_API = "https://pddata.dtcc.com/ppd/api/general/bucketname"
DEFAULT_BUCKET = "kgc0418-tdw-data-0"
# feed key -> (folder, file stem, first date a GET succeeds). Older files answer HEAD with 200 but GET with 403.
FEEDS = {
    "CFTC_IR": ("cftc", "CFTC_CUMULATIVE_RATES", dt.date(2024, 12, 4)),
    "CFTC_CR": ("cftc", "CFTC_CUMULATIVE_CREDITS", dt.date(2024, 12, 4)),
    "CFTC_EQ": ("cftc", "CFTC_CUMULATIVE_EQUITIES", dt.date(2024, 12, 4)),
    "CFTC_FX": ("cftc", "CFTC_CUMULATIVE_FOREX", dt.date(2024, 12, 4)),
    "CFTC_CO": ("cftc", "CFTC_CUMULATIVE_COMMODITIES", dt.date(2024, 12, 4)),
    "SEC_CR": ("sec", "SEC_CUMULATIVE_CREDITS", dt.date(2024, 12, 4)),
    "SEC_EQ": ("sec", "SEC_CUMULATIVE_EQUITIES", dt.date(2024, 12, 4)),
    "SEC_IR": ("sec", "SEC_CUMULATIVE_RATES", dt.date(2024, 12, 4)),
    "CA_IR": ("ca", "CA_CUMULATIVE_RATES", dt.date(2025, 12, 1)),
    "CA_CR": ("ca", "CA_CUMULATIVE_CREDITS", dt.date(2025, 12, 1)),
    "CA_EQ": ("ca", "CA_CUMULATIVE_EQUITIES", dt.date(2025, 12, 1)),
}


def _bucket():
    try:
        b = http.get_text(BUCKET_API, retries=1).strip().strip('"')
        if re.fullmatch(r"[a-z0-9.-]{3,63}", b):
            return b
    except http.FetchError:
        pass
    return DEFAULT_BUCKET


def _url(bucket, key, day):
    folder, stem, _ = FEEDS[key]
    return "https://%s.s3.amazonaws.com/%s/eod/%s_%04d_%02d_%02d.zip" % (bucket, folder, stem, day.year, day.month, day.day)


def _sample(bucket, out_dir, limit):
    index = http.get_json("https://%s.s3.amazonaws.com/dashboard/Cumulative.json" % bucket)
    files, rows = [], 0
    for key in FEEDS:
        entries = [e for e in index.get(key, []) if e.get("rowCount")]
        if not entries:
            continue
        entry = max(entries, key=lambda e: e["dissemDTM"])  # newest non-empty day
        z = http.open_remote_zip(entry["fullFilePath"])
        member = z.namelist()[0]
        dest = out_dir / key / (Path(member).stem + ".head.csv")
        dest.parent.mkdir(parents=True, exist_ok=True)
        n = 0
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8", errors="replace")):
                if i > limit:  # header + limit data rows
                    break
                fh.write(line)
                n += 1
        rows += max(0, n - 1)
        files.append(str(dest))
    return files, rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    bucket = _bucket()
    if limit is not None:
        files, rows = _sample(bucket, out_dir, limit)
        return {
            "files": files,
            "records": rows,
            "notes": "newest end-of-day file of %d feeds, first %d rows each (bucket %s)" % (len(files), limit, bucket),
        }
    files, got, missing = [], 0, 0
    today = dt.date.today()
    for key, (folder, stem, start) in FEEDS.items():
        day = today
        while day >= start:
            dest = out_dir / key / (stem + "_%04d_%02d_%02d.zip" % (day.year, day.month, day.day))
            if not dest.exists():
                try:
                    http.download(_url(bucket, key, day), dest, retries=2)
                except http.FetchError as e:
                    if e.status in (403, 404):  # no file for that day yet / not published
                        missing += 1
                        day -= dt.timedelta(days=1)
                        continue
                    raise
            files.append(str(dest))
            got += 1
            day -= dt.timedelta(days=1)
    return {"files": files[:20], "records": got, "notes": "%d daily zips, %d days without a file" % (got, missing)}
