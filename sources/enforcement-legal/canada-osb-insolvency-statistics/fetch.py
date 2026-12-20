"""Fetch canada-osb-insolvency-statistics: Canada Office of the Superintendent of Bankruptcy insolvency statistics.

Open Government Portal (CKAN) packages published by the OSB: historic monthly and annual insolvency statistics from
1987 (consumer and business bankruptcies and proposals by province), receiverships, annual insolvency rates and the
insolvency statistics overview. Resources are XLSX/CSV workbooks.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N resources (of about 6 packages' resources)
  limit=None -> every resource of every package; existing files are skipped
"""

from pathlib import Path

from ofd import http

CKAN = "https://open.canada.ca/data/api/3/action/package_show"
PACKAGES = [
    "0e52f1b0-089a-430e-bbd1-1367d7328a2e",  # Annual Insolvency Rates
    "4444b25a-cd38-46b8-bfb8-15e5d28ba4e7",  # Insolvency Statistics in Canada
    "858ed816-f7f0-4c8a-99ea-674887319b08",  # Receiverships annual
    "abc37c0b-9dc2-42f3-945c-54be2d1b0f0d",  # Receiverships monthly
    "ed4d48f3-750f-4eeb-93f9-cb62be138264",  # Historic Insolvency Statistics annual (from 1987)
    "746709f1-c729-44a1-ba84-7be5eadd3664",  # Historic Insolvency Statistics monthly (from 1987)
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, titles = [], 0, []
    for pkg in PACKAGES:
        res = http.get_json(CKAN, params={"id": pkg})["result"]
        titles.append(res["title"])
        for r in res.get("resources", []):
            if limit is not None and n >= limit:
                break
            url = r.get("url") or ""
            if not url.startswith("http") or (r.get("format") or "").upper() not in ("XLSX", "XLS", "CSV", "JSON"):
                continue
            name = url.rsplit("/", 1)[-1].split("?")[0] or (r["id"] + ".bin")
            dest = out_dir / pkg[:8] / name
            if not dest.exists():
                try:
                    http.download(url, dest)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            files.append(str(dest))
            n += 1
    return {"files": files, "records": n, "notes": "packages: " + "; ".join(titles)}
