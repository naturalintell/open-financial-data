"""Fetch cdp-open-data-portal: CDP (formerly Carbon Disclosure Project) open data portal, data.cdp.net (Socrata).

Keyless Socrata site. Public datasets: city, state and region environmental disclosures (emissions inventories,
targets, hazards, adaptation, projects, A-list), Covenant of Mayors / GCoM data, plus historic corporate water,
forests and climate summaries (2011-2016) and company score tables. The corporate questionnaire responses from
CDP's current scoring programme are NOT here (they are sold or licensed on cdp.net).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the catalogue, the first ~N rows of one tabular dataset and the smallest uploaded workbook
  limit=None -> catalogue, every tabular dataset as paged SODA CSV files and every uploaded workbook (the 48 "file" assets, 630 MB of
                .xlsx holding the full public city / state responses) (resumable: finished files are skipped)
"""

import json
from pathlib import Path

from ofd import http
from ofd.kit import socrata

BASE = "https://data.cdp.net/"
SAMPLE_IDS = ["5fe7-nx93"]  # 2014 company water dataset (tabular); the smallest uploaded workbook is added automatically


def _catalogue():
    out, page = [], 1
    while True:
        r = http.get_json(BASE + "api/views.json", params={"limit": 200, "page": page})
        if not r:
            return out
        out += r
        page += 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    views = _catalogue()
    cat = out_dir / "catalogue.json"
    cat.write_text(
        json.dumps(
            [
                {
                    k: v.get(k)
                    for k in (
                        "id",
                        "name",
                        "description",
                        "assetType",
                        "category",
                        "tags",
                        "rowsUpdatedAt",
                        "createdAt",
                        "attribution",
                        "licenseId",
                        "blobId",
                        "blobFilename",
                        "blobFileSize",
                    )
                }
                for v in views
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    files, rows = [str(cat)], 0
    tabular = [v for v in views if v.get("assetType") == "dataset"]
    if limit is not None:
        tabular = [v for v in tabular if v["id"] in SAMPLE_IDS]
    blobs = sorted((v for v in views if v.get("assetType") == "file" and v.get("blobId")), key=lambda v: v.get("blobFileSize") or 0)
    if limit is not None:
        blobs = blobs[:1]  # smallest uploaded workbook, kept whole (a cut-off xlsx is unreadable)
    for v in blobs:
        dest = out_dir / "files" / (v["id"] + ".xlsx")
        if not dest.exists():
            dest.parent.mkdir(exist_ok=True)
            http.download(
                BASE + "api/views/%s/files/%s" % (v["id"], v["blobId"]),
                dest,
                params={"download": "true", "filename": v.get("blobFilename", "")},
            )
        files.append(str(dest))
    for v in tabular:
        # rows.csv exports are retired (HTTP 410); the SODA endpoint serves the same rows in pages
        if limit is not None:
            dest = out_dir / "datasets" / (v["id"] + ".csv")
            dest.parent.mkdir(exist_ok=True)
            r = http.get(socrata.resource_url("data.cdp.net", v["id"], "csv"), params={"$limit": limit, "$order": socrata.ORDER})
            dest.write_bytes(r.content)
            files.append(str(dest))
            rows += socrata.csv_data_rows(r.text)
            continue
        total = socrata.count_rows("data.cdp.net", v["id"])
        for off in range(0, total, socrata.PAGE):
            dest = out_dir / "datasets" / v["id"] / ("page-%09d.csv" % off)
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                params = {"$limit": socrata.PAGE, "$offset": off, "$order": socrata.ORDER}
                http.download(socrata.resource_url("data.cdp.net", v["id"], "csv"), dest, params=params)
            files.append(str(dest))
    return {
        "files": files[:20],
        "records": rows if limit is not None else len(tabular) + len(blobs),
        "notes": "%d catalogue entries, %d tabular datasets, %d workbooks %s"
        % (len(views), len(tabular), len(blobs), "(sample)" if limit else "saved"),
    }
