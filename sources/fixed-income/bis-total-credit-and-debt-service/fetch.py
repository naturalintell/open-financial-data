"""Fetch bis-total-credit-and-debt-service: BIS bulk CSVs for credit to the non-financial sector and related indicators.

Four small datasets from https://data.bis.org/bulkdownload (flat CSV, one zip each):
  WS_TC          total credit to the non-financial sector (households, corporates, government), by lender type
                 and valuation, quarterly, 1940s-present, ~45 economies
  WS_DSR         debt service ratios (private non-financial sector)
  WS_CREDIT_GAP  credit-to-GDP ratios, trend and gaps (Basel III countercyclical buffer indicator)
  WS_GLI         global liquidity indicators (cross-border and foreign-currency credit to non-banks)

fetch(out_dir, limit=None)
  limit=N    -> sample: read each zip's directory over HTTP Range and save the first N KB of each CSV member
                (cut at a line boundary)
  limit=None -> download the four zips whole (about 2.4 MB), resumable
"""

from pathlib import Path

from ofd import http

BASE = "https://data.bis.org/static/bulk/%s_csv_flat.zip"
DATASETS = ["WS_TC", "WS_DSR", "WS_CREDIT_GAP", "WS_GLI"]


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
