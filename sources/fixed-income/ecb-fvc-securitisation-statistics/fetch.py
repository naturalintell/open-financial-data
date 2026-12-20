"""Fetch ecb-fvc-securitisation-statistics: ECB statistics on euro-area financial vehicle corporations (securitisation SPVs).

Quarterly balance-sheet stocks, transactions, write-offs, and securitised-loan data reported by FVCs
(the special purpose vehicles that issue ABS, RMBS and CMBS), by country, sector, instrument and maturity.
SDMX 2.1 REST API, dataflow FVC (12 dimensions). One request per reference area keeps responses small.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: euro area (U2), Germany and France, only the last N observations per series
  limit=None -> every reference area, full history (2009-Q4 onward), plus the code lists (SDMX structure XML)
"""

from pathlib import Path

from ofd import http

API = "https://data-api.ecb.europa.eu/service"
SAMPLE_AREAS = ["U2", "DE", "FR"]


def _areas():
    """Reference areas that actually have FVC series (one lastN=1 pass, data only)."""
    text = http.get_text(API + "/data/FVC", params={"format": "csvdata", "detail": "dataonly", "lastNObservations": 1}, timeout=120)
    lines = text.splitlines()
    head = lines[0].split(",")
    idx = head.index("REF_AREA")
    return sorted({ln.split(",")[idx] for ln in lines[1:] if ln})


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    areas = SAMPLE_AREAS if limit else _areas()
    if not areas:
        raise http.FetchError("no FVC reference areas found")
    for area in areas:
        dest = out_dir / ("FVC_%s.csv" % area)
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        params = {"format": "csvdata", "detail": "dataonly"}
        if limit:
            params["lastNObservations"] = limit
        text = http.get_text(API + "/data/FVC/Q.%s.........." % area, params=params, timeout=300)
        dest.write_text(text, encoding="utf-8")
        rows += max(0, text.count("\n") - 1)
        files.append(str(dest))
    struct = out_dir / "FVC_structure.xml"
    if limit is None and not struct.exists() or limit:
        xml = http.get_text(API + "/dataflow/ECB/FVC", params={"references": "descendants", "detail": "referencepartial"}, timeout=120)
        struct.write_text(xml, encoding="utf-8")
        files.append(str(struct))
    return {"files": files, "records": rows, "notes": "%d reference areas" % len(areas)}
