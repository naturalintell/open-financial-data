"""Fetch oecd-pension-statistics: OECD Global Pension Statistics and Pensions at a Glance (SDMX 2.1 CSV).

Keyless OECD data API (https://sdmx.oecd.org/public/rest). One CSV per dataflow:
  Global Pension Statistics (OECD.DAF.CM, DSD_FP): DF_FPS main database, DF_WI asset allocation, DF_BC benefit
     payments and contributions, DF_PA assets earmarked for retirement, DF_MB membership, DF_OC operating
     costs, DF_SPS structure of asset-backed pensions.
  Pensions at a Glance (OECD.ELS.SPD, DSD_PAG): DF_PAG indicators, DF_PRR replacement rates, DF_PW pension
     wealth, DF_DPS design of pension systems.
The API allows about 60 data queries per hour, so the fetcher makes one request per dataflow.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N dataflows, restricted to REF_AREA = USA
  limit=None -> every dataflow, all countries and years (resumable: existing files skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://sdmx.oecd.org/public/rest/data/"
FLOWS = [  # (agency, dataflow id, number of key dimensions)
    ("OECD.DAF.CM", "DSD_FP@DF_FPS", 7),
    ("OECD.DAF.CM", "DSD_FP@DF_WI", 7),
    ("OECD.DAF.CM", "DSD_FP@DF_BC", 7),
    ("OECD.DAF.CM", "DSD_FP@DF_PA", 7),
    ("OECD.DAF.CM", "DSD_FP@DF_MB", 7),
    ("OECD.DAF.CM", "DSD_FP@DF_OC", 7),
    ("OECD.DAF.CM", "DSD_FP@DF_SPS", 7),
    ("OECD.ELS.SPD", "DSD_PAG@DF_PAG", 7),
    ("OECD.ELS.SPD", "DSD_PAG@DF_PRR", 7),
    ("OECD.ELS.SPD", "DSD_PAG@DF_PW", 7),
    ("OECD.ELS.SPD", "DSD_PAG@DF_DPS", 7),
]
CSV = {"Accept": "application/vnd.sdmx.data+csv; charset=utf-8"}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for agency, flow, ndim in FLOWS[: (limit or len(FLOWS))]:
        dest = out_dir / ("%s.csv" % flow.replace("@", "_"))
        if limit is None and dest.exists():
            files.append(str(dest))
            continue
        key = "all" if limit is None else "USA" + "." * (ndim - 1)
        url = "%s%s,%s/%s" % (BASE, agency, flow, key)
        resp = http.get(url, params={"dimensionAtObservation": "AllDimensions"}, headers=CSV, timeout=300)
        text = resp.text
        if not text.startswith("DATAFLOW"):
            raise http.FetchError("unexpected OECD response for %s: %r" % (flow, text[:120]), resp.status, url)
        dest.write_text(text, encoding="utf-8")
        rows += text.count("\n") - 1
        files.append(str(dest))
    return {"files": files[:20], "records": rows, "notes": "%d dataflows" % len(files)}
