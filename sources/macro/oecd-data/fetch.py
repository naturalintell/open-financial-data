"""Fetch oecd-data: the OECD Data Explorer SDMX 2.1 REST API (sdmx.oecd.org/public/rest), keyless.

About 1,550 dataflows (national accounts, prices, labour, trade, tax, health, education, environment, regional,
house prices, productivity, ...). Saved files:
  structure/dataflows.xml            catalogue of every dataflow (name, description, DSD reference)
  data/{agency}__{flow}__{ver}.csv.gz   the whole flow as SDMX-CSV (codes, gzip as served; ~10x smaller than the CSV)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N highest-priority dataflows, last observation per series only (lastNObservations=1)
  limit=None -> every dataflow in full, resumable (existing files skipped). Flows the API refuses (HTTP 4xx/5xx after retries)
                are listed in data/_failed.txt and the run continues.
OECD documents a fair-use limit of 60 data downloads per hour (an older notice says 20/hour, 20/minute) and blocks clients temporarily
above it (HTTP 429). The full run therefore paces itself at one data request per OECD_MIN_INTERVAL seconds (default 61) and sleeps
10 minutes then retries when it still gets a 429, so 1,557 flows take about 26 hours. Sample mode pauses 1 s.
"""

import os
import re
import time
from pathlib import Path

from ofd import http

BASE = "https://sdmx.oecd.org/public/rest"
PRIORITY = [
    "DSD_PRICES@DF_PRICES_ALL",
    "DSD_NAMAIN1@DF_QNA",
    "DSD_RHPI@DF_RHPI_ALL",
    "DSD_ALFS@DF_SUMTAB",
    "DSD_AN_HOUSE_PRICES@DF_HOUSE_PRICES",
    "DSD_G20_PRICES@DF_G20_PRICES",
]


def _flows(out_dir):
    xml = http.get_text(BASE + "/dataflow/all", timeout=180)
    (out_dir / "structure").mkdir(parents=True, exist_ok=True)
    (out_dir / "structure" / "dataflows.xml").write_text(xml, encoding="utf-8")
    flows = []
    for block in xml.split("<structure:Dataflow ")[1:]:
        m = re.match(r'id="([^"]+)" agencyID="([^"]+)" version="([^"]+)"', block)
        if m:
            flows.append((m.group(2), m.group(1), m.group(3)))
    if not flows:
        raise RuntimeError("no dataflows parsed from %s/dataflow/all (format changed?)" % BASE)
    rank = lambda f: (PRIORITY.index(f[1]) if f[1] in PRIORITY else len(PRIORITY), f[0], f[1])
    return sorted(flows, key=rank)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    flows = _flows(out_dir)
    chosen = flows if limit is None else flows[:limit]
    files, nbytes, failed = [str(out_dir / "structure" / "dataflows.xml")], 0, []
    for agency, fid, ver in chosen:
        dest = out_dir / "data" / ("%s__%s__%s.csv.gz" % (agency, fid.replace("@", "_"), ver))
        if not dest.exists():
            params = {"format": "csv"}
            if limit is not None:
                params["lastNObservations"] = 1
            err = None
            for attempt in range(1 if limit is not None else 4):
                try:
                    http.download(
                        "%s/data/%s,%s,%s/all" % (BASE, agency, fid, ver),
                        dest,
                        params=params,
                        headers={"Accept-Encoding": "gzip"},
                        timeout=900,
                        resume=False,
                    )
                    err = None
                    break
                except http.FetchError as e:
                    err = e
                    if e.status != 429:
                        break
                    time.sleep(600)  # blocked for exceeding the hourly quota: wait it out
            if err is not None:
                failed.append("%s,%s,%s\t%s" % (agency, fid, ver, err))
                continue
            time.sleep(1.0 if limit is not None else float(os.environ.get("OECD_MIN_INTERVAL", "61")))
        files.append(str(dest))
        nbytes += dest.stat().st_size
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {
        "files": files,
        "records": len(chosen) - len(failed),
        "notes": "%d of %d dataflows ok (%d failed), %d gz bytes" % (len(chosen) - len(failed), len(flows), len(failed), nbytes),
    }
