"""Fetch eurostat-government-debt-and-bond-yields: Eurostat government debt and interest-rate datasets (SDMX-CSV).

Five keyless datasets from the Eurostat dissemination API (SDMX 2.1, format SDMX-CSV), one CSV each:
  gov_10q_ggdebt   quarterly government consolidated gross debt by instrument and sector (EU, euro area, members)
  gov_10dd_edpt1   annual EDP deficit/debt notification tables (deficit, debt, interest, GDP)
  irt_lt_mcby_m    monthly Maastricht-criterion long-term government bond yields, 1985-
  irt_lt_gby10_m   monthly 10-year government bond yields (all members, other countries)
  irt_st_m         monthly short-term interest rates (3-month interbank, T-bill style)
Endpoint: https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/<dataset>?format=SDMX-CSV

fetch(out_dir, limit=None)
  limit=N    -> sample: each dataset is read through the same request but cut after about N KB at a line boundary
  limit=None -> all five datasets in full (about 71 MB; gov_10q_ggdebt takes ~3 minutes server side), existing files skipped
"""

from pathlib import Path

from ofd import http

API = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/"
DATASETS = ["irt_lt_mcby_m", "irt_lt_gby10_m", "irt_st_m", "gov_10dd_edpt1", "gov_10q_ggdebt"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = None if limit is None else max(1, limit) * 1024
    files, rows = [], 0
    for name in DATASETS:
        dest = out_dir / (name + ".csv")
        if not dest.exists():
            resp = http.get(API + name, params={"format": "SDMX-CSV"}, max_bytes=cap, timeout=600)
            body = resp.content
            if resp.truncated:
                body = body[: body.rfind(b"\n") + 1]
            if not body.startswith(b"DATAFLOW"):
                raise RuntimeError("unexpected Eurostat response for %s: %r" % (name, body[:80]))
            dest.write_bytes(body)
        files.append(str(dest))
        rows += max(0, sum(1 for _ in open(dest, "rb")) - 1)
    return {"files": files, "records": rows, "notes": "%d datasets, %d observations" % (len(files), rows)}
