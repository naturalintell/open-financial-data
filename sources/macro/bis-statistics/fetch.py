"""Fetch bis-statistics: the BIS Data Portal bulk download (data.bis.org/bulkdownload), all 27 statistical datasets.

Central bank policy rates, effective exchange rates, credit to the non-financial sector, debt securities, locational and
consolidated banking statistics, OTC and exchange-traded derivatives, property prices, payments (CPMI), US-dollar exchange rates...
Each dataset is a zip of one flat CSV (WS_*_csv_flat.zip) with full labels. The link list is scraped from the bulk page so new
datasets are picked up automatically.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N datasets (smallest first); each zip's CSV member is read through HTTP Range and
                cut at ~1 MB (no full download)
  limit=None -> every csv_flat zip, whole (about 715 MB zipped, 38 GB unzipped). Resumable: existing zips are skipped.
"""

import re
from pathlib import Path

from ofd import http

SITE = "https://data.bis.org"
PAGE = SITE + "/bulkdownload"
LINK = re.compile(r"/static/bulk/(WS_[A-Z0-9_]+)_csv_flat\.zip")
SAMPLE_BYTES = 1_000_000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = sorted(set(LINK.findall(http.get_text(PAGE))))
    if not names:
        raise RuntimeError("no csv_flat links on %s (page layout changed?)" % PAGE)
    sizes = {n: http.content_length("%s/static/bulk/%s_csv_flat.zip" % (SITE, n)) or 0 for n in names}
    names.sort(key=lambda n: sizes[n])  # smallest first: a sample then covers several datasets cheaply
    chosen = names if limit is None else names[:limit]
    files, nbytes = [], 0
    for n in chosen:
        url = "%s/static/bulk/%s_csv_flat.zip" % (SITE, n)
        if limit is None:
            dest = out_dir / (n + "_csv_flat.zip")
            if not dest.exists():
                http.download(url, dest, timeout=600)
        else:
            z = http.open_remote_zip(url)
            member = z.infolist()[0]
            with z.open(member) as fh:
                buf = fh.read(SAMPLE_BYTES)
            buf = buf[: buf.rfind(b"\n") + 1]
            dest = out_dir / (n + ".head.csv")
            dest.write_bytes(buf)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {"files": files, "records": len(chosen), "notes": "%d of %d datasets, %d bytes" % (len(chosen), len(names), nbytes)}
