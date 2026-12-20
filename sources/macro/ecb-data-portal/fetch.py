"""Fetch ecb-data-portal: the ECB Data Portal (formerly Statistical Data Warehouse) SDMX 2.1 REST API, keyless.

104 ECB dataflows: exchange rates (EXR), monetary and balance sheet statistics (BSI, MIR, IVF), prices (ICP/HICP), BoP, securities
(SEC, SHS), money markets (EST, EMMS, MMSR), surveys (SPF, CES, SAFE, BLS), projections (MPD), real-time database (RTD), financial
stress (CISS), payments (PSS), supervisory data (SUP, CBD2), yield curves (YC), and more.

Saved files:
  structure/dataflows.xml          catalogue of dataflows
  data/{FLOW}.csv.gz               each dataflow in full as SDMX-CSV (format=csvdata), gzip as served

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N dataflows from a small-flows-first list (EST, CISS, EWT, ...), last 3 observations per series (lastNObservations=3)
  limit=None -> every dataflow in full, resumable. SKIP defaults to flows covered by dedicated nodes (YC, SEC, BLS, CBD2, SUP);
                set ECB_INCLUDE_ALL=1 in the environment to take them too. Several flows are multi-GB uncompressed (EXR 1.3 GB);
                download time is dominated by ECB's server, so run it unattended.
"""

import os
import re
import time
from pathlib import Path

from ofd import http

BASE = "https://data-api.ecb.europa.eu/service"
PRIORITY = ["EXR", "ICP", "BSI", "MIR", "EST", "BOP", "SPF", "FM", "IVF", "CISS", "RTD", "MPD"]
SAMPLE_FIRST = ["EST", "CISS", "EWT", "CLIFS", "CMT", "BKN"]  # small flows that answer in seconds
SKIP = {"YC", "SEC", "BLS", "CBD2", "SUP"}  # have their own nodes: ecb-yield-curves, ecb-bank-lending-survey, ...


def _flows(out_dir):
    xml = http.get_text(BASE + "/dataflow/ECB?format=sdmx-2.1", timeout=120)
    (out_dir / "structure").mkdir(parents=True, exist_ok=True)
    (out_dir / "structure" / "dataflows.xml").write_text(xml, encoding="utf-8")
    ids = re.findall(r'<str:Dataflow [^>]*?id="([^"]+)"', xml)
    if not ids:
        raise RuntimeError("no dataflows parsed from the ECB dataflow list (format changed?)")
    if os.environ.get("ECB_INCLUDE_ALL") != "1":
        ids = [i for i in ids if i not in SKIP]
    return sorted(ids, key=lambda i: (PRIORITY.index(i) if i in PRIORITY else len(PRIORITY), i)), ids


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    flows, ids = _flows(out_dir)
    if limit is not None:  # small flows first so a sample returns quickly
        small = [i for i in SAMPLE_FIRST if i in ids]
        flows = small + [i for i in flows if i not in small]
    chosen = flows if limit is None else flows[:limit]
    files, nbytes, failed = [str(out_dir / "structure" / "dataflows.xml")], 0, []
    for fid in chosen:
        dest = out_dir / "data" / (fid + ".csv.gz")
        if not dest.exists():
            params = {"format": "csvdata"}
            if limit is not None:
                params["lastNObservations"] = 3
            try:
                http.download(
                    "%s/data/%s" % (BASE, fid), dest, params=params, headers={"Accept-Encoding": "gzip"}, timeout=1800, resume=False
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
        "notes": "%d of %d dataflows ok (%d failed), %d gz bytes" % (len(chosen) - len(failed), len(flows), len(failed), nbytes),
    }
