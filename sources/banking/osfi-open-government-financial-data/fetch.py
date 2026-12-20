"""Fetch osfi-open-government-financial-data: OSFI regulatory returns of every federally regulated financial institution,
published on Canada's Open Government portal (CKAN) since 2025-26 as complete CSV datasets.

Nine datasets: Banks, Foreign bank branches, Loan companies, Trust companies, Retail associations, Life insurance,
Property and casualty, Fraternal benefit societies, and "Who we regulate". Each holds one CSV per return
(for banks: M4 monthly consolidated balance sheet, BA Basel III capital adequacy, E3 expected credit losses,
LR leverage, P3 income statement, ...), plus data dictionaries and user manuals.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N kilobytes of the first two CSVs of every dataset (HTTP Range), cut at a
                line boundary, plus the CKAN package metadata
  limit=None -> every CSV, data dictionary (xlsx) and user manual (pdf) of the nine datasets, streamed to disk
                (resumable: existing files are skipped; about 6.6 GB)
"""

import json
from pathlib import Path

from ofd import http

API = "https://open.canada.ca/data/api/action/package_show"
DATASETS = {
    "banks": "91ed76b4-a1a2-4f87-9c4c-59cd64f7a9de",
    "foreign-bank-branches": "c6879faf-2bc7-4c84-999c-0626ae33ec84",
    "loan-companies": "79c99c29-deff-4093-9c55-fde484d20028",
    "trust-companies": "203bb08d-fdff-46f6-93ec-00e5d1d76a81",
    "retail-associations": "af61ecdd-1a40-4630-8e75-1470e721f318",
    "life-insurance": "1358284b-26e7-4c69-abd8-398d3da2c270",
    "property-and-casualty": "4c6c515f-7c44-4bb6-ab56-c5f79f75f705",
    "fraternal-benefit-societies": "7ad44bfe-aa26-4b5b-930b-e7845023dd4c",
    "who-we-regulate": "b27ec3ef-7338-4e76-a6fd-128339a92df5",
}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows, nbytes = [], 0, 0
    for slug, pid in DATASETS.items():
        pkg = http.get_json(API, params={"id": pid})["result"]
        d = out_dir / slug
        d.mkdir(exist_ok=True)
        (d / "package.json").write_text(json.dumps(pkg, ensure_ascii=False, indent=1), encoding="utf-8")
        res = [r for r in pkg.get("resources", []) if r.get("url")]
        csvs = [r for r in res if (r.get("format") or "").upper() == "CSV"]
        extras = [
            r
            for r in res
            if (r.get("format") or "").upper() in ("XLSX", "PDF")
            and "fr" not in r["url"].rsplit("/", 1)[-1].lower().split("_")[-1:]
            and "manuel" not in r["url"].lower()
            and "guide_fr" not in r["url"].lower()
        ]
        wanted = csvs[:2] if limit is not None else csvs + extras
        for r in wanted:
            name = r["url"].rsplit("/", 1)[-1]
            dest = d / name
            if limit is not None:
                raw = http.get(r["url"], max_bytes=int(limit) * 1024).content
                if (r.get("format") or "").upper() == "CSV":
                    raw = raw[: raw.rfind(b"\n") + 1]
                    rows += raw.count(b"\n") - 1
                dest.write_bytes(raw)
            elif not dest.exists():
                http.download(r["url"], dest)
                if dest.suffix.lower() == ".csv":
                    rows += 0
            nbytes += dest.stat().st_size
            files.append(str(dest))
    return {"files": files[:25], "records": rows, "notes": "%d files, %d bytes written" % (len(files), nbytes)}
