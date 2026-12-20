"""Fetch world-bank-international-debt-statistics: the World Bank IDS bulk download.

IDS_CSV.zip holds the full International Debt Statistics database (external debt of low- and
middle-income countries by creditor, instrument and maturity, plus series and country metadata).
Source: https://databankfiles.worldbank.org/public/ddpext_download/IDS_CSV.zip (about 12 MB zipped).

fetch(out_dir, limit=None)
  limit=N    -> sample: read the zip's directory remotely with HTTP Range and save the first N KB (about)
                of each CSV member, truncated at a line boundary, as <member>.head.csv
  limit=None -> download the whole zip once, extract every member (resumable: finished files skipped)
"""

import zipfile
from pathlib import Path

from ofd import http

URL = "https://databankfiles.worldbank.org/public/ddpext_download/IDS_CSV.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    if limit is not None:
        z = http.open_remote_zip(URL)
        infos = [i for i in z.infolist() if not i.is_dir()]
        manifest = ["%s\t%d" % (i.filename, i.file_size) for i in infos]
        (out_dir / "zip_manifest.tsv").write_text("\n".join(manifest) + "\n", encoding="utf-8")
        files.append(str(out_dir / "zip_manifest.tsv"))
        for info in infos:
            with z.open(info) as fh:
                raw = fh.read(max(1, limit) * 1024)
            raw = raw[: raw.rfind(b"\n") + 1] if b"\n" in raw else raw
            dest = out_dir / (Path(info.filename).name + ".head.csv")
            dest.write_bytes(raw)
            files.append(str(dest))
            records += raw.count(b"\n")
        return {
            "files": files,
            "records": records,
            "notes": "zip has %d members, %d bytes uncompressed" % (len(infos), sum(i.file_size for i in infos)),
        }
    zpath = out_dir / "IDS_CSV.zip"
    if not zpath.exists():
        http.download(URL, zpath)
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            dest = out_dir / Path(info.filename).name
            if not dest.exists():
                with z.open(info) as src, open(dest, "wb") as dst:
                    while True:
                        buf = src.read(1 << 20)
                        if not buf:
                            break
                        dst.write(buf)
            files.append(str(dest))
            records += sum(1 for _ in open(dest, "rb"))
    return {"files": files, "records": records, "notes": "extracted all members"}
