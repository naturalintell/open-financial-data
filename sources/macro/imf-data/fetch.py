"""Fetch imf-data: the IMF's public SDMX 2.1 API (api.imf.org) - IFS-successor datasets, WEO, BOP, IIP, DOTS/IMTS, GFS, CPI, COFER, FSI, etc.

The old dataservices.imf.org JSON service has been retired (host no longer resolves); the replacement is
https://api.imf.org/external/sdmx/2.1 (keyless). For each current dataflow we save:
  structure/dataflows.xml          the dataflow catalogue (234 flows, including dated *_VINTAGE snapshots)
  data/{agency}__{flow}.xml        SDMX-ML structure-specific data for the whole flow  (GET data/{agency},{flow}/all)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N non-vintage dataflows, last observation per series only (lastNObservations=1)
  limit=None -> every non-vintage dataflow in full (set INCLUDE_VINTAGES=1 in the env to also take the *_VINTAGE snapshots;
                resumable: existing files are skipped)
"""

import os
import re
from pathlib import Path

from ofd import http

BASE = "https://api.imf.org/external/sdmx/2.1"
FLOW = re.compile(r'<str:Dataflow [^>]*?agencyID="([^"]+)" id="([^"]+)" version="([^"]+)"')
# small, high-value flows first so a sample is meaningful
FIRST = ["COFER", "WEO", "CPI", "PCPS", "BOP", "IMTS"]


def _flows(out_dir):
    xml = http.get_text(BASE + "/dataflow/all/all/latest")
    (out_dir / "structure").mkdir(parents=True, exist_ok=True)
    (out_dir / "structure" / "dataflows.xml").write_text(xml, encoding="utf-8")
    flows = FLOW.findall(xml)
    if not flows:
        raise RuntimeError("no dataflows parsed from %s/dataflow (format changed?)" % BASE)
    vint = os.environ.get("INCLUDE_VINTAGES") == "1"
    flows = [f for f in flows if vint or "_VINTAGE" not in f[1]]
    order = lambda f: (FIRST.index(f[1]) if f[1] in FIRST else len(FIRST), f[0], f[1])
    return sorted(flows, key=order)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    flows = _flows(out_dir)
    chosen = flows if limit is None else flows[:limit]
    files, nbytes = [str(out_dir / "structure" / "dataflows.xml")], 0
    for agency, fid, ver in chosen:
        dest = out_dir / "data" / ("%s__%s.xml" % (agency, fid))
        if not dest.exists():
            params = {"lastNObservations": 1} if limit is not None else None
            http.download("%s/data/%s,%s/all" % (BASE, agency, fid), dest, params=params, timeout=600, resume=False)
        files.append(str(dest))
        nbytes += dest.stat().st_size
    return {
        "files": files,
        "records": len(chosen),
        "notes": "%d of %d dataflows, %d data bytes (sample uses lastNObservations=1)" % (len(chosen), len(flows), nbytes),
    }
