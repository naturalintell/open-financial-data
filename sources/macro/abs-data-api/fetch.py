"""Fetch abs-data-api: the Australian Bureau of Statistics Data API (data.api.abs.gov.au), an SDMX 2.1 REST service, keyless.

~1,230 dataflows: CPI, national accounts (ANA), labour force, wage price index, retail and international trade, building approvals,
lending indicators, balance of payments, population and migration, Census 2016/2021 tables by LGA/SA, agriculture, business counts.
Saved files:
  structure/dataflows.xml      catalogue of dataflows
  data/{flow}.csv.gz           each dataflow in full as SDMX-CSV with labels (every cell "code: label"), gzip as served

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N dataflows of a macro priority list (CPI, ANA_AGG, LF, ...), last observation per series only
  limit=None -> every dataflow in full (the *_REMOTE aliases are skipped), resumable; failures go to data/_failed.txt
"""

import re
import time
from pathlib import Path

from ofd import http

BASE = "https://data.api.abs.gov.au/rest"
LABELLED_CSV = "application/vnd.sdmx.data+csv;labels=both"  # SDMX-CSV whose cells read "code: label"
PRIORITY = ["CPI", "ANA_AGG", "LF", "WPI", "RT", "BA_GCCSA", "LEND_HOUSING", "BOP", "ITGS", "ERP_Q"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    (out_dir / "structure").mkdir(exist_ok=True)
    xml = http.get_text(BASE + "/dataflow/all", params={"detail": "allcompletestubs"}, timeout=180)
    (out_dir / "structure" / "dataflows.xml").write_text(xml, encoding="utf-8")
    ids = [i for i in re.findall(r'<structure:Dataflow id="([^"]+)"', xml) if not i.endswith("_REMOTE")]
    if not ids:
        raise RuntimeError("no dataflows parsed from the ABS dataflow list (format changed?)")
    ids.sort(key=lambda i: (PRIORITY.index(i) if i in PRIORITY else len(PRIORITY), i))
    chosen = ids if limit is None else ids[:limit]
    files, nbytes, failed = [str(out_dir / "structure" / "dataflows.xml")], 0, []
    for fid in chosen:
        dest = out_dir / "data" / (fid + ".csv.gz")
        if not dest.exists():
            params = {"lastNObservations": 1} if limit is not None else None
            try:
                http.download(
                    "%s/data/%s/all" % (BASE, fid), dest, params=params, headers={"Accept": LABELLED_CSV, "Accept-Encoding": "gzip"}, timeout=1800, resume=False
                )
            except http.FetchError as e:
                failed.append("%s\t%s" % (fid, e))
                continue
            time.sleep(0.5)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {
        "files": files,
        "records": len(chosen) - len(failed),
        "notes": "%d of %d dataflows ok (%d failed), %d gz bytes" % (len(chosen) - len(failed), len(ids), len(failed), nbytes),
    }
