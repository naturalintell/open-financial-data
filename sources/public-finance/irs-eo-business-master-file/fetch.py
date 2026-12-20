"""Fetch irs-eo-business-master-file: IRS Exempt Organizations registry extracts.

Files (all keyless, static):
  EO BMF regional extracts  https://www.irs.gov/pub/irs-soi/eo1.csv eo2 eo3 eo4 eo_xx eo_pr
      (one row per exempt organisation: EIN, name, address, subsection, ruling date, NTEE, assets/income codes)
  Publication 78 (deductible-gifts list)   https://apps.irs.gov/pub/epostcard/data-download-pub78.zip
  Automatic revocation list                https://apps.irs.gov/pub/epostcard/data-download-revocation.zip
The 990-N e-postcard file is deliberately left out: it carries officers' personal email addresses.

  limit=N    -> sample mode: first N MB of each file (zips: first N MB of the single text member,
                read through HTTP Range)
  limit=None -> every file in full (resumable; about 600 MB uncompressed)
"""

from pathlib import Path

from ofd import http

CSVS = ["https://www.irs.gov/pub/irs-soi/%s.csv" % n for n in ("eo1", "eo2", "eo3", "eo4", "eo_xx", "eo_pr")]
ZIPS = ["https://apps.irs.gov/pub/epostcard/data-download-pub78.zip", "https://apps.irs.gov/pub/epostcard/data-download-revocation.zip"]


def _trim(path):
    b = path.read_bytes()
    path.write_bytes(b[: b.rfind(b"\n") + 1])


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = limit * 1024 * 1024 if limit else None
    files, rows = [], 0
    for url in CSVS:
        dest = out_dir / url.rsplit("/", 1)[1]
        if cap or not dest.exists():
            info = http.download(url, dest, max_bytes=cap, resume=cap is None)
            if info["truncated"]:
                _trim(dest)
        rows += dest.read_bytes().count(b"\n") - 1
        files.append(str(dest))
    for url in ZIPS:
        z = http.open_remote_zip(url)
        for info in z.infolist():
            dest = out_dir / info.filename
            if cap is None and dest.exists():
                files.append(str(dest))
                continue
            with z.open(info) as src, open(dest, "wb") as out:
                left = cap
                while True:
                    buf = src.read(1 << 20 if left is None else min(1 << 20, left))
                    if not buf:
                        break
                    out.write(buf)
                    if left is not None:
                        left -= len(buf)
                        if left <= 0:
                            break
            if cap:
                _trim(dest)
            rows += dest.read_bytes().count(b"\n")
            files.append(str(dest))
    return {"files": files, "records": rows, "notes": "%d files" % len(files)}
