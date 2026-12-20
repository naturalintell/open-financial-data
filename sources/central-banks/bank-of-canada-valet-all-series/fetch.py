"""Fetch bank-of-canada-valet-all-series: every series in the Bank of Canada Valet API (keyless), one request per series.

  https://www.bankofcanada.ca/valet/lists/series/json              catalogue of ~16,500 series (name, label, description)
  https://www.bankofcanada.ca/valet/observations/<series>/json      full observation history of one series
Covers FX (FXUSDCAD, daily from 2017 and monthly from 1971), policy and market rates, balance sheet, banking statistics
(A4_*, chartered-bank lending), commodity price indices (BCPI), CPI and inflation measures, financial-system and
survey data (BOS, CES, SLOS). The source bank-of-canada-valet-yields holds 66 yield/auction groups; those series
are included here again, so the overlap is declared in source.json.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: catalogue plus the observations of the first N series in a spread across the catalogue
  limit=None -> catalogue plus every series, one JSON file each (sharded in 100 sub-directories); resumable
"""

import json
from pathlib import Path

from ofd import http

B = "https://www.bankofcanada.ca/valet/"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cat = http.get_json(B + "lists/series/json", timeout=120)["series"]
    (out_dir / "series_catalogue.json").write_text(json.dumps(cat, ensure_ascii=False))
    files, n = [str(out_dir / "series_catalogue.json")], 0
    names = sorted(cat)
    if limit is not None:
        step = max(len(names) // limit, 1)
        names = names[::step][:limit]
    for i, name in enumerate(names):
        dest = out_dir / ("s%02d" % (sum(map(ord, name)) % 100)) / (name.replace("/", "_") + ".json")
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        try:
            d = http.get_json("%sobservations/%s/json" % (B, name), timeout=120)
        except http.FetchError as e:
            if e.status in (400, 404):
                continue
            raise
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(json.dumps(d, ensure_ascii=False))
        files.append(str(dest))
        n += len(d.get("observations", []))
    return {"files": files, "records": n, "notes": "%d series in catalogue" % len(cat)}
