"""Fetch colombia-supersociedades-financials: NIIF/IFRS financial statements filed with Superintendencia de Sociedades.

Socrata open-data datasets on datos.gov.co (SODA API, keyless, CSV export, 50,000 rows/request):
  6hqw-m3dm  Caratula (cover sheet per filing)        pfdp-zks5  Estado de Situacion Financiera (balance sheet)
  prwj-nzxa  Estado de Resultado Integral (income)    y3gh-x5g7  Otro Resultado Integral
  ctcp-462n  Estado de Flujo de Efectivo (cash flow)
Each row is one XBRL concept value (NIT company id, filing number, taxonomy, concept label, period, value).

fetch(out_dir, limit=None)
  limit=N    -> sample: first N rows of each of the 5 datasets (one request each)
  limit=None -> all rows (~45M) in 50,000-row CSV chunks, resumable (existing chunk files skipped)
"""

from pathlib import Path

from ofd import http

BASE = "https://www.datos.gov.co/resource/%s"
DATASETS = ["6hqw-m3dm", "pfdp-zks5", "prwj-nzxa", "y3gh-x5g7", "ctcp-462n"]
PAGE = 50000


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for ds in DATASETS:
        total = int(http.get_json(BASE % (ds + ".json"), params={"$select": "count(*)"})[0]["count"])
        want = total if limit is None else min(limit, total)
        offset = 0
        while offset < want:
            n = min(PAGE, want - offset)
            # sample chunks are short; keep them out of the full run's chunk names so they are never mistaken for complete chunks
            dest = out_dir / ds / ("%s_%09d%s.csv" % (ds, offset, "" if limit is None else ".sample"))
            if not dest.exists():
                r = http.get(BASE % (ds + ".csv"), params={"$limit": n, "$offset": offset, "$order": ":id"}, timeout=180)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(r.content)
            if len(files) < 30:
                files.append(str(dest))
            offset += n
            rows += n
    return {"files": files, "records": rows, "notes": "CSV chunks of up to 50,000 rows ordered by :id"}
