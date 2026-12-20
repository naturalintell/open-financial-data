"""Fetch un-hs-classification: Harmonized System and related product classifications with concordances.

  1. UN Comtrade reference classification files (keyless JSON), one per classification vintage:
     HS (latest), H0 (HS1992), H1 (HS1996), H2 (HS2002), H3 (HS2007), H4 (HS2012), H5 (HS2017), H6 (HS2022),
     S1-S4 and SS (SITC revisions 1-4, combined), B4/B5 (BEC), EB*, ... listed in
     https://comtradeapi.un.org/files/v1/app/reference/ListofReferences.json
  2. UN Statistics Division conversion and correlation tables between HS vintages and to SITC4 / BEC5 (xlsx, raw):
     https://unstats.un.org/unsd/classifications/Econ/tables/<name>ConversionAndCorrelationTables.xlsx
  3. datasets/harmonized-system (GitHub, ODC-PDDL): HS6 codes with section and level, CSV.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the Comtrade HS and H6 files, the first conversion xlsx and the GitHub csvs
  limit=None -> every classification file in the Comtrade list, every xlsx, and the GitHub csvs
"""

import json
from pathlib import Path

from ofd import http

REF = "https://comtradeapi.un.org/files/v1/app/reference/"
UNSD = "https://unstats.un.org/unsd/classifications/Econ/tables/%sConversionAndCorrelationTables.xlsx"
CONVERSIONS = ["HS2022toHS2017", "HS2017toHS2012", "HS2022toSITC4", "HS2017toSITC4", "HS2022toBEC5"]
GITHUB = "https://raw.githubusercontent.com/datasets/harmonized-system/main/data/%s.csv"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "comtrade").mkdir(parents=True, exist_ok=True)
    index = http.get_json(REF + "ListofReferences.json")
    (out_dir / "ListofReferences.json").write_text(json.dumps(index), encoding="utf-8")
    files = [str(out_dir / "ListofReferences.json")]
    cmd = [r for r in index["results"] if r["category"].startswith("cmd:")]
    if limit is not None:
        cmd = [r for r in cmd if r["category"] in ("cmd:HS", "cmd:H6")]
    n = 0
    for r in cmd:
        name = r["fileuri"].rsplit("/", 1)[-1]
        dest = out_dir / "comtrade" / name
        text = http.get_text(r["fileuri"])
        dest.write_text(text, encoding="utf-8")
        n += len(json.loads(text).get("results", []))
        files.append(str(dest))
    for name in CONVERSIONS[:1] if limit is not None else CONVERSIONS:
        dest = out_dir / (name + ".xlsx")
        if not dest.exists():
            http.download(UNSD % name, dest)
        files.append(str(dest))
    for stem in ("harmonized-system", "sections"):
        dest = out_dir / (stem + ".csv")
        dest.write_text(http.get_text(GITHUB % stem), encoding="utf-8")
        files.append(str(dest))
        n += dest.read_text(encoding="utf-8").count("\n") - 1
    return {"files": files, "records": n, "notes": "%d comtrade classification files" % len(cmd)}
