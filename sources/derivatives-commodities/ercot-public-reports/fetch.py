"""Fetch ercot-public-reports: ERCOT public market reports (Texas power market), keyless MIS document service.

ERCOT's Market Information System lists every published report document by report type id through
  https://www.ercot.com/misapp/servlets/IceDocListJsonWS?reportTypeId=<id>      (JSON list of documents)
and serves each document through
  https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=<DocID>   (zip holding a CSV)
Report types fetched (id, content, retention):
  13060  Historical DAM load zone and hub prices, one zip per year from 2010 (hourly)
  13061  Historical RTM load zone and hub prices, one zip per year from 2010 (15-minute settlement point prices)
  12331  DAM settlement point prices, daily, about 60 days retained
  12301  Real-time settlement point prices at resource nodes, hubs and load zones, 15-minute files, about 7 days retained
  12340  System-wide demand, 5-minute, rolling
  12315  Short-term system adequacy report, hourly, rolling
  10008  Settlement points list and electrical buses mapping
The rolling reports only cover the retention window, so a scheduled crawl is needed for history beyond the annual archives.
ERCOT's newer Public API (apiexplorer.ercot.com) needs a registered account and is not used.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest documents of each report type
  limit=None -> every document listed for every report type (resumable by DocID)
"""

from pathlib import Path

from ofd import http

LIST = "https://www.ercot.com/misapp/servlets/IceDocListJsonWS"
GET = "https://www.ercot.com/misdownload/servlets/mirDownload"
REPORTS = {
    13060: "dam_hist_lz_hub",
    13061: "rtm_hist_lz_hub",
    12331: "dam_spp",
    12301: "rtm_spp",
    12340: "system_demand",
    12315: "st_adequacy",
    10008: "settlement_points",
}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    for rid, label in REPORTS.items():
        d = http.get_json(LIST, params={"reportTypeId": rid}, retries=3)
        docs = [x["Document"] for x in d["ListDocsByRptTypeRes"].get("DocumentList", [])]
        docs = [x for x in docs if not x["FriendlyName"].endswith("_xml")]  # csv and xml twins exist; keep csv
        docs.sort(key=lambda x: x["PublishDate"], reverse=True)
        if limit:
            docs = docs[:limit]
        for doc in docs:
            dest = out_dir / label / ("%s_%s.zip" % (doc["DocID"], doc["FriendlyName"]))
            if not (dest.exists() and dest.stat().st_size > 0):
                http.download(GET, dest, params={"doclookupId": doc["DocID"]}, retries=3)
            files.append(str(dest))
            nbytes += dest.stat().st_size
    return {"files": files[:40], "records": len(files), "notes": "%d documents, %d bytes compressed" % (len(files), nbytes)}
