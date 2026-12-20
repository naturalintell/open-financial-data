"""Fetch australia-asic-registers: ASIC registers published as open data on data.gov.au (CKAN).

Datasets (CKAN package ids): asic-companies (all Australian companies), asic-business-names,
asic-afs-licensee, asic-credit-licensee, asic-afs-authorised-representative, asic-credit-representative,
asic-financial-adviser, asic-registered-auditor, asic-smsf (SMSF auditors), asic-liquidator,
asic-banned-disqualified-org, asic-banned-disqualified-per.
Each package has a 'Current' CSV (refreshed weekly) plus a help file PDF with the field dictionary.

fetch(out_dir, limit=None)
  limit=N    -> sample: first N*1000 bytes of every dataset's CSV (sample N=100)
  limit=None -> full CSV of every dataset plus its help-file PDF (resumable; ~1 GB total)
"""

from pathlib import Path

from ofd import http

CKAN = "https://data.gov.au/data/api/3/action/package_show"
PACKAGES = [
    "asic-companies",
    "asic-business-names",
    "asic-afs-licensee",
    "asic-credit-licensee",
    "asic-afs-authorised-representative",
    "asic-credit-representative",
    "asic-financial-adviser",
    "asic-registered-auditor",
    "asic-smsf",
    "asic-liquidator",
    "asic-banned-disqualified-org",
    "asic-banned-disqualified-per",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes, notes = [], 0, []
    for pkg in PACKAGES:
        try:
            info = http.get_json(CKAN, params={"id": pkg})["result"]
        except (http.FetchError, KeyError) as e:
            notes.append("%s: %s" % (pkg, e))
            continue
        res = info.get("resources", [])
        csvs = [r for r in res if (r.get("format") or "").upper() == "CSV" and "help" not in (r.get("name") or "").lower()]
        pdfs = [r for r in res if (r.get("format") or "").upper() == "PDF"]
        picks = csvs[:1] + (pdfs[:1] if limit is None else [])
        for r in picks:
            ext = "csv" if (r.get("format") or "").upper() == "CSV" else "pdf"
            # truncated sample files get their own name so a later full run never treats them as complete
            dest = out_dir / pkg / ("%s%s.%s" % (pkg, ".sample" if limit else "", ext))
            if dest.exists():
                files.append(str(dest))
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            res_dl = http.download(r["url"], dest, max_bytes=limit * 1000 if limit else None)
            nbytes += res_dl["bytes"]
            files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "; ".join(notes) or "%d bytes downloaded" % nbytes}
