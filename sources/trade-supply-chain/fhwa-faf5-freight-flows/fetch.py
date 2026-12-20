"""Fetch fhwa-faf5-freight-flows: BTS/FHWA Freight Analysis Framework version 5 (FAF5.7.1) flow tables.

Origin-destination freight flows (tons, value in 2017 and current dollars, ton-miles) by FAF zone, mode,
SCTG 2-digit commodity and trade type, 2017-2024 estimates plus forecasts to 2050, and a reprocessed
1997-2012 state-level history. Files come as zips from faf.ornl.gov (CSV edition; the *_access zips are
Microsoft Access copies of the same data and are skipped).

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N data rows of the main CSV, read through HTTP Range from the remote zip
  limit=None -> the zips below plus the metadata workbook, resumable (existing files skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://faf.ornl.gov/faf5/Data/Download_Files/"
FULL = ["FAF5.7.1", "FAF5.7.1_HiLoForecasts", "FAF5.7.1_Reprocessed_1997-2012_State"]
META = ["https://faf.ornl.gov/faf5/data/FAF5_metadata.xlsx", "https://faf.ornl.gov/faf5/data/CFS%20area%20code%20-%20FAF5%20zone%20id.xlsx"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for m in META:
        dest = out_dir / m.rsplit("/", 1)[1].replace("%20", "_")
        if not dest.exists():
            http.download(m, dest, resume=False)
        files.append(str(dest))
    if limit:
        z = http.open_remote_zip(BASE + FULL[0] + ".zip")
        name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        want, got, buf = limit + 1, 0, []
        with z.open(name) as fh:
            for line in fh:
                buf.append(line)
                got += 1
                if got >= want:
                    break
        dest = out_dir / ("head_" + name)
        dest.write_bytes(b"".join(buf))
        files.append(str(dest))
        return {"files": files, "records": got - 1, "notes": "first %d rows of %s via Range" % (got - 1, name)}
    for n in FULL:
        dest = out_dir / (n + ".zip")
        if not dest.exists():
            http.download(BASE + n + ".zip", dest, timeout=900)
        files.append(str(dest))
    return {"files": files, "records": 0, "notes": "3 zips downloaded raw; unzip to CSV"}
