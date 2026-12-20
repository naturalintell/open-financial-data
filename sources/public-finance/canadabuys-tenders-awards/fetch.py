"""Fetch canadabuys-tenders-awards: CanadaBuys open data (federal tender notices, award notices, contract history).

CanadaBuys (Public Services and Procurement Canada) publishes keyless CSV extracts:
  tenderNoticeComplete          every tender notice since the CanadaBuys launch (2022-)
  awardNoticeComplete           every award notice
  contractHistoryComplete       contracts awarded by PSPC and agencies using its service, with amendments
  *Historical                   the pre-CanadaBuys archives (tenders 2009-2022, awards 2012-2022, contracts 2009-2023)
Catalogue: https://open.canada.ca/data/en/dataset/6abd20d4-7a1c-4b38-baa2-9525d0bb2fd2 (tender notices),
           .../a1acb126-9ce8-40a9-b889-5da2b1dd20cb (awards), .../4fe645a1-ffcd-40c1-9385-2c771be956a4 (contracts)

  limit=N    -> sample mode: the first N files of the list below, first 1 MB each (HTTP Range)
  limit=None -> all six files in full (about 2 GB), resumable (existing files skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://canadabuys.canada.ca/opendata/pub/"
FILES = [
    "awardNoticeComplete-avisAttributionComplet.csv",
    "tenderNoticeComplete-avisAppelOffresComplet.csv",
    "contractHistoryComplete-contratsOctroyesComplet.csv",
    "2012-2022-awardNoticeHistorical-avisAttributionHistorique.csv",
    "2009-2022-tenderNoticeHistorical-AvisAppelOffresHistorique.csv",
    "2009-2023-contractHistoryHistorical-contratsOctroyesHistorique.csv",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = FILES if limit is None else FILES[:limit]
    files, nbytes = [], 0
    for n in names:
        dest = out_dir / n
        if limit is not None or not dest.exists():
            info = http.download(BASE + n, dest, max_bytes=1 << 20 if limit is not None else None, resume=limit is None)
            nbytes += info["bytes"]
            if info["truncated"]:
                b = dest.read_bytes()
                dest.write_bytes(b[: b.rfind(b'"\r\n') + 3] if b.rfind(b'"\r\n') > 0 else b[: b.rfind(b"\n") + 1])
        files.append(str(dest))
    rows = sum(Path(f).read_bytes().count(b"\n") for f in files) if limit is not None else 0
    return {"files": files, "records": rows, "notes": "%d files, %d bytes downloaded this run" % (len(files), nbytes)}
