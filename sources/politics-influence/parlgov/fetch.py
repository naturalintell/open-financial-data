"""Fetch parlgov: ParlGov, parties, elections and cabinets of established democracies.

Single zipped release of all tables (csv, utf-8): https://parlgov.org/data/parlgov-development_csv-utf-8.zip (6.6 MB).
Tables include country, party (with left-right and family codes), election, election_result, cabinet, cabinet_party,
and the denormalised view_party, view_election, view_cabinet. The development version was last stamped Nov 2023.

The 2024 release (August 2024, newer than the website zip) is also taken from Harvard Dataverse doi:10.7910/DVN/2VZ5ZC (CC0):
the stable view_*.tab tables plus codebook and readme (the .db and .xlsx duplicates are skipped).

Output: parlgov-development_csv-utf-8.zip, csv/<table>.csv and dataverse_2024/<file>
fetch(out_dir, limit=None)
  limit=N    -> same download (the file is small); only N csv tables are unpacked
  limit=None -> the whole zip and all tables
"""

import zipfile
from pathlib import Path

from ofd import http

URL = "https://parlgov.org/data/parlgov-development_csv-utf-8.zip"
DV = "https://dataverse.harvard.edu"
DV_DOI = "doi:10.7910/DVN/2VZ5ZC"  # ParlGov 2024 Release


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    zpath = out_dir / "parlgov-development_csv-utf-8.zip"
    if not zpath.exists():
        http.download(URL, zpath)
    files, n = [str(zpath)], 0
    (out_dir / "csv").mkdir(exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        names = [m for m in z.namelist() if m.lower().endswith(".csv")]
        for m in names if limit is None else names[:limit]:
            dest = out_dir / "csv" / Path(m).name
            dest.write_bytes(z.read(m))
            files.append(str(dest))
            n += 1
    try:
        listing = http.get_json(DV + "/api/datasets/:persistentId/versions/:latest/files", params={"persistentId": DV_DOI})["data"]
        for f in listing:
            df = f["dataFile"]
            if not df["filename"].lower().endswith((".tab", ".md", ".txt")):
                continue
            dest = out_dir / "dataverse_2024" / df["filename"]
            if not dest.exists():
                http.download("%s/api/access/datafile/%d" % (DV, df["id"]), dest)
            files.append(str(dest))
    except http.FetchError:
        pass  # the website zip alone is a complete development release
    return {"files": files, "records": n, "notes": "%d csv tables plus the 2024 Dataverse release" % n}
