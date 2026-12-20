"""Fetch gdelt: GDELT 2.0 Events, Mentions and Global Knowledge Graph (GKG), every 15 minutes since 2015-02-18.

Each 15-minute slice has three zipped tab-separated files at https://data.gdeltproject.org/gdeltv2/:
  <YYYYMMDDHHMMSS>.export.CSV.zip    Events (CAMEO-coded actor/event/location records, one per event)
  <YYYYMMDDHHMMSS>.mentions.CSV.zip  Mentions (every article that mentions an event)
  <YYYYMMDDHHMMSS>.gkg.csv.zip       GKG 2.0 (themes, people, organizations, locations, tone, quotations per article)
Index files: lastupdate.txt (newest slice) and masterfilelist.txt (every file with size + md5, ~130 MB).
GDELT 1.0 (daily files, 1979-2013 events, 2013-2015 gkg) lives under /events/ and /gkg/ and is not fetched here.

Output: <out_dir>/raw/<slice>.<kind>.zip (untouched) and, in sample mode, <out_dir>/text/<slice>.<kind>.tsv (first 1 MB
of each file unzipped so the content can be inspected and token-measured).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest 15-minute slices, all three files each (about 4.5 MB per slice)
  limit=None -> every slice in masterfilelist.txt (resumable: existing zips are skipped; ~3 TB zipped)
"""

import io
import re
import zipfile
from pathlib import Path

from ofd import http

# data.gdeltproject.org needs TLS 1.3, which the LibreSSL behind macOS system python cannot do; the same bucket is
# served by Google Cloud Storage under this path, which works everywhere.
BASE = "https://storage.googleapis.com/data.gdeltproject.org/gdeltv2/"
KINDS = ["export.CSV", "mentions.CSV", "gkg.csv"]


def _lines(url, cache=None):
    if cache is not None:  # the master list is 130 MB: stream it from disk instead of holding it in memory
        if not cache.exists():
            http.download(url, cache)
        fh = open(cache, encoding="utf-8", errors="replace")
    else:
        fh = io.StringIO(http.get_text(url))
    with fh:
        for line in fh:
            parts = line.split()
            if len(parts) == 3:
                yield BASE + parts[2].rsplit("/", 1)[-1]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "raw").mkdir(parents=True, exist_ok=True)
    files, n_files = [], 0
    if limit is not None:
        newest = re.findall(r"/gdeltv2/(\d{14})\.", " ".join(_lines(BASE + "lastupdate.txt")))[0]
        # walk back from the newest slice in 15-minute steps until `limit` complete slices exist
        import datetime as dt

        t = dt.datetime.strptime(newest, "%Y%m%d%H%M%S")
        urls = []
        while len(urls) < 3 * limit:
            stamp = t.strftime("%Y%m%d%H%M%S")
            urls += [BASE + "%s.%s.zip" % (stamp, k) for k in KINDS]
            t -= dt.timedelta(minutes=15)
    else:
        urls = (u for u in _lines(BASE + "masterfilelist.txt", out_dir / "masterfilelist.txt") if u.endswith(".zip"))
    for url in urls:
        name = url.rsplit("/", 1)[-1]
        dest = out_dir / "raw" / name
        try:
            if not dest.exists():
                http.download(url, dest, retries=2)
        except http.FetchError as e:
            if e.status in (403, 404):  # a slice occasionally has a missing file
                continue
            raise
        n_files += 1
        if len(files) < 20:
            files.append(str(dest))
        if limit is not None:
            with zipfile.ZipFile(dest) as z:
                member = z.namelist()[0]
                with z.open(member) as fh:
                    head = fh.read(1_000_000)
            head = head[: head.rfind(b"\n") + 1] if b"\n" in head else head
            txt = out_dir / "text" / (name[:-4] + ".tsv")
            txt.parent.mkdir(parents=True, exist_ok=True)
            txt.write_bytes(head)
    return {"files": files, "records": n_files, "notes": "%d zip files (3 per 15-minute slice)" % n_files}
