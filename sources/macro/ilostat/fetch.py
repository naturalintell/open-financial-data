"""Fetch ilostat: ILOSTAT, the International Labour Organization's statistics database (rplumber.ilo.org), keyless.

About 1,970 indicator tables (employment, unemployment, wages and earnings, labour income share, working time, informality,
labour cost, strikes, social protection, ILO modelled estimates and projections, SDG labour indicators), 435 million observations,
for ~190 economies. One indicator = one tabular download with coded dimensions (codes are explained in the dictionary files).

Saved files:
  toc.csv                      indicator catalogue (id, label, description, frequency, period, n.records, database)
  dic/{var}.csv                code lists: the English label of every code used in the data (countries, sources, sex,
                               classifications, observation status, notes)
  data/{indicator_id}.csv.gz   all observations of one indicator, gzip as served

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N indicators with 1,000 to 300,000 records, labour-market headline tables first
  limit=None -> every indicator, resumable (existing files skipped)
"""

import csv
import io
from pathlib import Path

from ofd import http

BASE = "https://rplumber.ilo.org"
HEAD = ["UNE_DEAP_SEX_AGE_RT_A", "EAR_INEE_NOC_NB_A", "SDG_0111_SEX_AGE_RT_A", "EMP_2EMP_SEX_AGE_NB_A"]
DICTIONARIES = ["ref_area", "source", "sex", "classif1", "classif2", "obs_status", "note_classif", "note_indicator", "note_source", "indicator"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    toc_text = http.get_text(BASE + "/metadata/toc/indicator/", params={"lang": "en", "format": ".csv"}, timeout=180)
    (out_dir / "toc.csv").write_text(toc_text, encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(toc_text)))
    if not rows:
        raise RuntimeError("empty ILOSTAT table of contents")
    count = lambda r: int(r.get("n.records.all") or 0)
    if limit is not None:
        rows = [r for r in rows if 1000 <= count(r) <= 300000]
        rows.sort(key=lambda r: (r["id"] not in HEAD, r["id"]))
        rows = rows[:limit]
    files, nbytes, records = [str(out_dir / "toc.csv")], 0, 0
    (out_dir / "dic").mkdir(exist_ok=True)
    for var in DICTIONARIES:
        dest = out_dir / "dic" / (var + ".csv")
        dest.write_text(http.get_text(BASE + "/metadata/dic/", params={"var": var, "lang": "en", "format": ".csv"}, timeout=180), encoding="utf-8")
        files.append(str(dest))
    for r in rows:
        dest = out_dir / "data" / (r["id"] + ".csv.gz")
        if not dest.exists():
            http.download(
                BASE + "/data/indicator/",
                dest,
                params={"id": r["id"], "format": ".csv.gz"},
                headers={"Accept-Encoding": "identity"},
                timeout=900,
                resume=False,
            )
        files.append(str(dest))
        nbytes += dest.stat().st_size
        records += count(r)
    return {"files": files, "records": records, "notes": "%d indicators, %d gz bytes, %d records per TOC" % (len(rows), nbytes, records)}
