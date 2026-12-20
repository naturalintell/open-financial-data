"""Fetch latvia-ur-open-data: Latvian Register of Enterprises (Uzņēmumu reģistrs) open data on data.gov.lv.

The Register publishes ~29 CKAN datasets (all CC0): the main legal-entity register (register.csv),
beneficial owners (patiesie labuma guvēji), shareholders/members of limited liability companies, officers,
share capital, areas of activity, liquidations, reorganisations, insolvency, securing measures,
historic names, and annual report financial data (balance sheets, income and cash-flow statements).
The CKAN API (data.gov.lv/dati/api/3) lists the datasets and their resource URLs.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: for every dataset keep the first ~N rows of its first CSV resource
                (a Range request of N*400 bytes cut at the last full line)
  limit=None -> every CSV (or XLSX when no CSV) resource of every dataset, resumable
"""

from pathlib import Path

from ofd import http

CKAN = "https://data.gov.lv/dati/api/3/action/package_search"


def _datasets():
    res = http.get_json(CKAN, params={"fq": "organization:ur", "rows": 100})["result"]
    return res["results"]


def _resources(pkg):
    out = []
    for r in pkg["resources"]:
        name = (r.get("name") or "").lower()
        fmt = (r.get("format") or "").upper()
        url = r.get("url") or ""
        if "metadata" in name or name.endswith(".json") or fmt == "JSON" and any(x["format"].upper() == "CSV" for x in pkg["resources"]):
            continue
        if fmt not in ("CSV", "XLSX", "JSON"):
            continue
        out.append((r, fmt, url))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nrec = [], 0
    for pkg in _datasets():
        for r, fmt, url in _resources(pkg):
            base = url.rsplit("/", 1)[-1] or (r["id"] + "." + fmt.lower())
            dest = out_dir / pkg["name"] / base
            dest.parent.mkdir(parents=True, exist_ok=True)
            if limit is None:
                if not dest.exists():
                    http.download(url, dest)
                files.append(str(dest))
                continue
            if fmt != "CSV":
                continue
            raw = http.get(url, max_bytes=max(2048, limit * 400)).content
            if raw.count(b"\n") > 1:
                raw = raw[: raw.rfind(b"\n") + 1]
            dest.write_bytes(raw)
            nrec += raw.count(b"\n") - 1
            files.append(str(dest))
            break
    return {"files": files[:30], "records": nrec or None, "notes": "%d resource files" % len(files)}
