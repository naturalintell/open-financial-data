"""Fetch idb-projects-procurement-and-public-debt: IDB open-data portal (CKAN) lending, procurement and public-debt datasets.

Selected datasets from https://data.iadb.org (CC BY 4.0 unless the dataset page says otherwise): IDB Projects
(operations list, EN and ES), Project Procurement Contract Awards (~70 MB), bidding notices, climate finance
datasets 2016-2025, and the LAC (Standardized) Public Debt Database editions, plus the 1970-2005 global central
government debt dataset. CSV resources are downloaded through the datastore dump; other formats by their file URL.

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N datasets in DATASETS, each resource capped at 3 MB
  limit=None -> every dataset in DATASETS, whole resources (resumable: existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

CKAN = "https://data.iadb.org/api/3/action/package_show"
DATASETS = [
    "idb-projects-dataset",
    "latin-america-and-the-caribbean-standardized-public-debt-database-data-as-of-december-2024",
    "idb-project-procurement-contract-awards-data",
    "project-procurement-bidding-notices-and-notification-of-contract-awards",
    "idb-climate-finance-dataset-2025",
    "idb-climate-finance-dataset-2024",
    "latin-america-and-the-caribbean-public-debt-database-dec-2023",
    "latin-america-and-the-caribbean-public-debt-database-jun-2023",
    "latin-america-and-the-caribbean-public-debt-database-dec-2022",
    "latin-america-and-the-caribbean-public-debt-database-jun-2022",
    "latin-america-and-the-caribbean-public-debt-database-dec-2021",
    "latin-america-and-the-caribbean-public-debt-database-dec-2020",
    "latin-america-and-the-caribbean-public-debt-database-dec-2019",
    "latin-america-and-the-caribbean-public-debt-database-jun-2019",
    "public-debt-around-the-world-a-new-dataset-of-central-government-debt-1970-",
    "idb-group-impact-framework-portfolio-results-dataset",
]
WANT = {"CSV", "XLSX", "XLS"}


def _name(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)[:90]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cap = 3_000_000 if limit is not None else None
    files, n = [], 0
    for ds in DATASETS if limit is None else DATASETS[:limit]:
        pkg = http.get_json(CKAN, params={"id": ds})["result"]
        for res in pkg.get("resources", []):
            fmt = (res.get("format") or "").upper()
            if fmt not in WANT:
                continue
            url = res.get("url") or ""
            if fmt == "CSV" and not url.startswith("http"):
                if not res.get("datastore_active"):
                    continue
                url = "https://data.iadb.org/datastore/dump/%s?format=csv" % res["id"]
            ext = ".csv" if fmt == "CSV" else "." + fmt.lower()
            dest = (
                out_dir
                / ds[:60]
                / (
                    "%s_%s%s"
                    % (
                        res["id"][:8],
                        _name((res.get("name") or {}).get("en", "") if isinstance(res.get("name"), dict) else (res.get("name") or "")),
                        ext,
                    )
                )
            )
            if not dest.exists():
                try:
                    http.download(url, dest, max_bytes=cap, timeout=300, resume=False)
                except Exception:
                    continue
            files.append(str(dest))
            n += 1
    return {"files": files, "records": n, "notes": "%d resource files from %d datasets" % (n, len(DATASETS) if limit is None else limit)}
