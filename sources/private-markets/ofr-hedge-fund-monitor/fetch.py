"""Fetch ofr-hedge-fund-monitor: the Office of Financial Research Hedge Fund Monitor, a keyless JSON API with
aggregated hedge-fund data: SEC Form PF statistics (fpf: assets, leverage, liquidity, stress tests, by strategy),
CFTC Traders in Financial Futures positions of hedge funds (tff), FICC sponsored repo (ficc), and the
Senior Credit Officer Opinion Survey on dealer financing terms (scoos).

API: https://data.financialresearch.gov/hf/v1/  (metadata/mnemonics, series/multifull)
fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N series of each dataset
  limit=None -> all ~500 series (fetched 20 at a time with multifull)
"""

import json
from pathlib import Path

from ofd import http

API = "https://data.financialresearch.gov/hf/v1"
CHUNK = 20


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    catalog = http.get_json(API + "/metadata/mnemonics", params={"output": "by_dataset"})
    (out_dir / "mnemonics_by_dataset.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    files = [str(out_dir / "mnemonics_by_dataset.json")]
    n = 0
    for dataset, series in catalog.items():
        names = [s["mnemonic"] for s in series]
        if limit is not None:
            names = names[:limit]
        dest = out_dir / (dataset + "_series.jsonl")
        with open(dest, "w", encoding="utf-8") as fh:
            for i in range(0, len(names), CHUNK):
                part = http.get_json(API + "/series/multifull", params={"mnemonics": ",".join(names[i : i + CHUNK])})
                for mnemonic, body in part.items():
                    fh.write(json.dumps({"mnemonic": mnemonic, "dataset": dataset, **body}, ensure_ascii=False) + "\n")
                    n += 1
        files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d series across %d datasets" % (n, len(catalog))}
