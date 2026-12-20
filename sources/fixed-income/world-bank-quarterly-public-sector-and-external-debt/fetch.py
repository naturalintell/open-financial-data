"""Fetch world-bank-quarterly-public-sector-and-external-debt: World Bank quarterly debt databases (bulk CSV zips).

  QPSD_CSV.zip  Quarterly Public Sector Debt (source 20): gross and net public sector debt by sub-sector,
                maturity, instrument, creditor residence and currency, ~100 economies, quarterly from 1995
  SDDS_CSV.zip  Quarterly External Debt Statistics SDDS (source 22): external debt by sector, instrument and
                maturity, quarterly from 1998 (IMF/WB joint database)
Each zip holds a wide CSV (one row per country x indicator, one column per quarter) plus country, series and
footnote tables. Files are at https://databankfiles.worldbank.org/public/ddpext_download/<name>.zip

fetch(out_dir, limit=None)
  limit=N    -> sample: read each zip's directory over HTTP Range and save the first N KB of every member
                (cut at a line boundary) as <zip>__<member>.head.csv
  limit=None -> download both zips whole (about 121 MB), resumable
"""

from pathlib import Path

from ofd import http

BASE = "https://databankfiles.worldbank.org/public/ddpext_download/%s.zip"
DATASETS = ["QPSD_CSV", "SDDS_CSV"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    for name in DATASETS:
        url = BASE % name
        if limit is None:
            dest = out_dir / (name + ".zip")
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
            dest = out_dir / ("%s__%s.head.csv" % (name, Path(info.filename).stem))
            dest.write_bytes(raw)
            files.append(str(dest))
            records += max(0, raw.count(b"\n") - 1)
            notes.append("%s: %d bytes uncompressed" % (info.filename, info.file_size))
    return {"files": files, "records": records, "notes": "; ".join(notes) or "zips downloaded whole"}
