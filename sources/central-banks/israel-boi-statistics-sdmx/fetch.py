"""Fetch israel-boi-statistics-sdmx: Bank of Israel statistics database (SDMX 3.0 REST, Fusion Edge Server, keyless).

  Catalogue: https://edge.boi.gov.il/FusionEdgeServer/sdmx/v2/structure/dataflow/BOI.STATISTICS   (43 dataflows, XML)
  Data:      https://edge.boi.gov.il/FusionEdgeServer/sdmx/v2/data/dataflow/BOI.STATISTICS/<ID>/1.0/?format=csv[&lastNObservations=N]
Dataflows cover exchange rates (EXR), bank balance sheets and financial statements (BBS_99, BFR_99), interest rates and
credit volumes (BIR, BIR_MRTG_99, CCIR), BOI rate (BR), balance of payments (BOP), debt aggregates, real estate, institutional
investors (INSINV), mutual funds, TASE securities, Telbor, inflation expectations and zero yield curve (ZCM), ACH/RTGS payments, etc.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first 4 dataflows (ACC, ATM, BBS_99, BFR_99 unless they are large) with lastNObservations=N
  limit=None -> every dataflow's complete CSV; resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

B = "https://edge.boi.gov.il/FusionEdgeServer/sdmx/v2/"


def dataflows():
    xml = http.get_text(B + "structure/dataflow/BOI.STATISTICS", timeout=120)
    return re.findall(r'<str:Dataflow [^>]*?id="([^"]+)"', xml), xml


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ids, xml = dataflows()
    cat = out_dir / "dataflows.xml"
    cat.write_text(xml, encoding="utf-8")
    files, n = [str(cat)], 0
    use = ids[:4] if limit is not None else ids
    for fid in use:
        dest = out_dir / ("%s.csv" % fid)
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        url = "%sdata/dataflow/BOI.STATISTICS/%s/1.0/" % (B, fid)
        params = {"format": "csv"}
        if limit is not None:
            params["lastNObservations"] = limit
        try:
            raw = http.get(url, params=params, timeout=600).content
        except http.FetchError as e:
            if e.status in (404, 400, 500):
                continue
            raise
        dest.write_bytes(raw)
        files.append(str(dest))
        n += raw.count(b"\n")
    return {"files": files, "records": n, "notes": "%d dataflows listed" % len(ids)}
