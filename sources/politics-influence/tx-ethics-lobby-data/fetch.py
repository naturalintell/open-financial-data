"""Fetch tx-ethics-lobby-data: Texas Ethics Commission lobby activity reports, bulk CSV zip.

https://prd.tecprd.ethicsefile.com/public/lobby/public/TEC_LA_CSV.zip (about 17 MB, 130 MB unzipped):
  LaCvr (report covers: lobbyist, filer, totals), LaSub (subject matters lobbied, incl. bill numbers),
  LaEnt (entities/clients), LaGift, LaFood, LaTran (transportation), LaEvnt, LaAwrd, LaDock, LaI4E and
  LobbyLAR-ReadMe.txt (record layouts).

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N KiB of every member, read through HTTP Range from the remote zip, cut at a line boundary
  limit=None -> download the complete zip and keep it plus the extracted members
"""

import zipfile
from pathlib import Path

from ofd import http

URL = "https://prd.tecprd.ethicsefile.com/public/lobby/public/TEC_LA_CSV.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is None:
        zp = out_dir / "TEC_LA_CSV.zip"
        if not zp.exists():
            http.download(URL, zp)
        with zipfile.ZipFile(zp) as z:
            z.extractall(out_dir)
            for n in z.namelist():
                files.append(str(out_dir / n))
        return {"files": files, "records": 0, "notes": "full zip downloaded and extracted"}
    z = http.open_remote_zip(URL)
    for info in z.infolist():
        with z.open(info.filename) as fh:
            raw = fh.read(limit * 1024)
        if b"\n" in raw and len(raw) >= limit * 1024:
            raw = raw[: raw.rindex(b"\n") + 1]
        dest = out_dir / info.filename
        dest.write_bytes(raw)
        files.append(str(dest))
        rows += raw.count(b"\n")
    return {"files": files, "records": rows, "notes": "first %d KiB of each member" % limit}
