"""Fetch bea-nipa-flat-files: every NIPA series in BEA's flat text files (no API key).

Files under https://apps.bea.gov/national/Release/TXT/ :
  TablesRegister.txt, SeriesRegister.txt   metadata: table ids, series codes, labels, units
  NipaDataA.txt / NipaDataQ.txt / NipaDataM.txt   annual, quarterly, monthly observations (SeriesCode,Period,Value)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N files of the list, each cut at 3 MB
  limit=None -> all five files in full (about 85 MB), resumable
"""

from pathlib import Path

from ofd import http

BASE = "https://apps.bea.gov/national/Release/TXT/"
FILES = ["TablesRegister.txt", "SeriesRegister.txt", "NipaDataA.txt", "NipaDataQ.txt", "NipaDataM.txt"]
SAMPLE_BYTES = 3_000_000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = FILES if limit is None else FILES[:limit]
    files, rows = [], 0
    for name in names:
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + name, dest, max_bytes=None if limit is None else SAMPLE_BYTES)
        files.append(str(dest))
        rows += sum(1 for _ in open(dest, "rb"))
    return {"files": files, "records": rows, "notes": "%d files; lines counted across files" % len(files)}
