"""Fetch fr-dgfip-bofip-tax-doctrine: the BOFiP-Impots, the French tax administration's published doctrine in force.

Official open dataset of the DGFiP on data.economie.gouv.fr (Opendatasoft Explore API v2.1, dataset `bofip-vigueur`,
~9,200 documents: BOI commentary sections on every tax, plus news items). One record = one BOI document or news item
with `contenu` (plain text) and `contenu_html`; only the plain text is requested.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N records of the most recent validity-year window
  limit=None -> every validity-year window from 1990 to the current year, 100 records per request (resumable at
                window level: a finished window file is skipped)
"""

import datetime
import json
from pathlib import Path

from ofd import http

API = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/bofip-vigueur/records"
SELECT = "type,titre,debut_de_validite,serie,division,identifiant_juridique,permalien,contenu"
PAGE = 100


def _window(year):
    return "debut_de_validite>=date'%d-01-01' AND debut_de_validite<=date'%d-12-31'" % (year, year)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    this_year = datetime.date.today().year
    years = [this_year] if limit is not None else list(range(this_year, 1989, -1))
    files, n = [], 0
    for y in years:
        dest = out_dir / ("bofip_%d.jsonl" % y)
        if limit is None and dest.exists():
            n += sum(1 for _ in open(dest, encoding="utf-8"))
            files.append(str(dest))
            continue
        rows, off = [], 0
        while True:
            want = PAGE if limit is None else min(PAGE, limit - len(rows))
            if want <= 0:
                break
            res = http.get_json(
                API, params={"select": SELECT, "where": _window(y), "order_by": "identifiant_juridique", "limit": want, "offset": off}
            )
            got = res.get("results") or []
            rows.extend(got)
            off += len(got)
            if len(got) < want or off >= int(res.get("total_count") or 0):
                break
        if not rows:
            continue
        tmp = dest.with_name(dest.name + ".part")
        with open(tmp, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        tmp.replace(dest)
        n += len(rows)
        files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d BOFiP documents across %d year file(s)" % (n, len(files))}
