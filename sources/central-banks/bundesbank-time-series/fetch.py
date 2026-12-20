"""Fetch bundesbank-time-series: the Deutsche Bundesbank time series databases via its keyless SDMX web service.

https://api.statistiken.bundesbank.de/rest/metadata/dataflow/BBK lists 94 dataflows (exchange rates BBEX3, banking
statistics BBK*, monetary aggregates, balance of payments, securities, interest rates, financial accounts...).
Requesting /rest/data/<dataflow> with Accept: application/vnd.bbk.data+csv-zip;version=1.0.0 returns every series of
the dataflow as a zip of CSV files (the plain CSV format is limited to 200 series per request). Saved as <flow>.zip;
flows without data (HTTP 404) are skipped.

fetch(out_dir, limit=None)
  limit=N    -> the first N dataflows in list order (the first three are small)
  limit=None -> all dataflows; resumable (existing zips skipped). Large flows take over a minute each to build.
"""

import re
import zipfile
from pathlib import Path

from ofd import http

API = "https://api.statistiken.bundesbank.de/rest"
ZIP_ACCEPT = {"Accept": "application/vnd.bbk.data+csv-zip;version=1.0.0"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = http.get_text(API + "/metadata/dataflow/BBK")
    (out_dir / "dataflows.xml").write_text(meta, encoding="utf-8")
    ids = re.findall(r'<structure:Dataflow agencyID="BBK" version="1\.0" id="([^"]+)"', meta)
    if limit:
        ids = ids[:limit]
    files, series_files, skipped = [str(out_dir / "dataflows.xml")], 0, []
    for flow in ids:
        dest = out_dir / (flow + ".zip")
        if not dest.exists():
            try:
                http.download(API + "/data/" + flow, dest, headers=ZIP_ACCEPT, timeout=900)
            except http.FetchError as e:
                if e.status in (404, 406):
                    skipped.append(flow)
                    continue
                raise
        files.append(str(dest))
        with zipfile.ZipFile(dest) as z:
            series_files += len(z.namelist())
    return {
        "files": files,
        "records": series_files,
        "notes": "%d dataflows downloaded (records = CSV files inside the zips); no data for: %s"
        % (len(ids) - len(skipped), ",".join(skipped)),
    }
