"""Fetch bis-debt-securities-statistics: BIS bulk CSV downloads for debt securities statistics.

Two datasets from https://data.bis.org/bulkdownload (flat CSV, one zip each):
  WS_DEBT_SEC2_PUB  international and domestic debt securities by issuer residence, sector, currency,
                    maturity, rate type, market (issues, redemptions, outstanding; quarterly, 1960s-)
  WS_NA_SEC_DSS     debt securities by sector from national accounts (stocks, transactions) in the BIS DSS
Both are huge when unzipped (about 9.1 GB and 3.6 GB), so the zips are kept as downloaded and
extraction is left to the processing stage.

fetch(out_dir, limit=None)
  limit=N    -> sample: read each zip's directory over HTTP Range and save the first N KB of each CSV
                member (cut at a line boundary) as <name>.head.csv
  limit=None -> download both zips whole (about 210 MB), resumable
"""

from pathlib import Path

from ofd import http

BASE = "https://data.bis.org/static/bulk/%s_csv_flat.zip"
DATASETS = ["WS_DEBT_SEC2_PUB", "WS_NA_SEC_DSS"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    for name in DATASETS:
        url = BASE % name
        if limit is None:
            dest = out_dir / (name + "_csv_flat.zip")
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            continue
        z = http.open_remote_zip(url)
        for info in z.infolist():
            if info.is_dir():
                continue
            with z.open(info) as fh:
                raw = fh.read(max(1, limit) * 1024)
            raw = raw[: raw.rfind(b"\n") + 1] if b"\n" in raw else raw
            dest = out_dir / (name + ".head.csv")
            dest.write_bytes(raw)
            files.append(str(dest))
            records += raw.count(b"\n") - 1
            notes.append("%s: %d bytes uncompressed" % (info.filename, info.file_size))
    return {"files": files, "records": records, "notes": "; ".join(notes) or "zips downloaded whole"}
