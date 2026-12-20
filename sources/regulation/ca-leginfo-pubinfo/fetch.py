"""Fetch ca-leginfo-pubinfo: California Legislative Information bulk database (PUBINFO).

https://downloads.leginfo.legislature.ca.gov/ holds, per two-year session, pubinfo_YYYY.zip (1989 ... 2027): tab-separated
table dumps (*.dat: BILL_TBL, BILL_HISTORY_TBL, BILL_ANALYSIS_TBL, BILL_DETAIL_VOTE_TBL, LAW_SECTION_TBL, CODES_TBL,
LEGISLATOR_TBL ...) plus one .lob file per long text (BILL_VERSION_TBL_n.lob = full bill text as CAML XML,
BILL_ANALYSIS_TBL_n.lob = committee analyses, LAW_SECTION_TBL_n.lob = a section of the current California codes).
Daily and weekday incremental zips (pubinfo_daily_Mon.zip, pubinfo_Mon.zip ...) carry changes.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: from the 2025-26 session zip (read remotely with HTTP Range requests, never downloaded
                whole) CODES_TBL.dat, the head of BILL_TBL.dat and the head of LAW_SECTION_TBL.dat, plus N bill-text
                .lob files and N code-section .lob files
  limit=None -> every session zip, 1989-present (about 9 GB compressed), resumable: existing zips are skipped
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://downloads.leginfo.legislature.ca.gov/"
SAMPLE_ZIP = "pubinfo_2025.zip"


def _session_zips():
    html = http.get_text(BASE)
    return sorted(set(re.findall(r'href="(pubinfo_(?:19|20)\d\d\.zip)"', html)), reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is None:
        for name in _session_zips():
            dest = out_dir / name
            if not dest.exists():
                http.download(BASE + name, dest)
            files.append(str(dest))
        return {"files": files, "records": len(files), "notes": "%d session zips" % len(files)}
    z = http.open_remote_zip(BASE + SAMPLE_ZIP)
    names = z.namelist()
    picks = ["CODES_TBL.dat"]
    picks += [n for n in names if n.startswith("BILL_VERSION_TBL_")][:limit]
    picks += [n for n in names if n.startswith("BILL_ANALYSIS_TBL_")][: max(1, limit // 4)]
    picks += [n for n in names if n.startswith("LAW_SECTION_TBL_")][:limit]
    for n in picks:
        dest = out_dir / n
        dest.write_bytes(z.read(n))
        files.append(str(dest))
    for n in ("BILL_TBL.dat", "LAW_SECTION_TBL.dat"):  # big tables: first 1 MB only
        with z.open(n) as fh:
            head = fh.read(1_000_000)
        dest = out_dir / (n + ".head")
        dest.write_bytes(head)
        files.append(str(dest))
    return {"files": files[:20], "records": len(picks), "notes": "sample from %s: %d files" % (SAMPLE_ZIP, len(files))}
