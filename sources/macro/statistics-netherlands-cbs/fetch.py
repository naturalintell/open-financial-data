"""Fetch statistics-netherlands-cbs: Statistics Netherlands (CBS) Open Data, the OData v3 service at opendata.cbs.nl, keyless.

~6,000 tables (4,900 Dutch, 1,080 English translations of the same data): national accounts, CPI, labour, housing and rents,
business statistics, income and wealth, trade, energy, population, regional (municipality, neighbourhood) statistics. The catalogue
carries RecordCount and ColumnCount per table, so size is known before downloading.

Saved files:
  catalogue.json                          ODataCatalog/Tables (title, summary, period, frequency, RecordCount, ColumnCount)
  zip/{id}.zip                            PRIMARY ROUTE: one bulk zip per table from datasets.cbs.nl/CSV/CBS/nl/{id}
                                          (Observations.csv in long format, code lists, Properties.csv): one request per table
  data/{id}/p{nnnnn}.json                 FALLBACK when the bulk zip is unavailable (404/5xx): OData v3 TypedDataSet pages
                                          (10,000 rows each, as served), plus code lists and DataProperties

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N tables with <= 25,000 rows (headline macro tables first); same path as the full run
                (bulk zip first, OData fallback limited to 2 pages)
  limit=None -> every Dutch-language table in full (set CBS_LANGUAGE=all to include the English twins, which repeat the same rows).
                About 4,900 zip requests; resumable, existing zips are skipped. The OData fallback is only used for tables
                without a zip and is crawled page by page.
"""

import json
import os
from pathlib import Path

from ofd import http

CATALOG = "https://opendata.cbs.nl/ODataCatalog/Tables"
FEED = "https://opendata.cbs.nl/ODataFeed/odata/%s"
ZIP = "https://datasets.cbs.nl/CSV/CBS/%s/%s"
HEAD = ["83131NED", "70936ned", "84106NED", "85264NED", "83693NED", "81589NED", "85037NED"]
SAMPLE_ROWS, SAMPLE_PAGES = 25000, 2


def _catalogue():
    items, url, params = [], CATALOG, {"$format": "json"}
    while url:
        page = http.get_json(url, params=params, timeout=120)
        items += page["value"]
        url, params = page.get("odata.nextLink"), None
    return items


def _table(out_dir, ident, max_pages):
    d = out_dir / "data" / ident
    d.mkdir(parents=True, exist_ok=True)
    feed = FEED % ident
    meta = http.get_json(feed, params={"$format": "json"})
    names = [v["name"] for v in meta["value"] if v["name"] not in ("TypedDataSet", "UntypedDataSet", "DataProperties")]
    for name in names + ["DataProperties"]:
        p = d / (name + ".json")
        if not p.exists():
            p.write_text(
                json.dumps(http.get_json("%s/%s" % (feed, name), params={"$format": "json"}), ensure_ascii=False), encoding="utf-8"
            )
    files, rows, page_no = [], 0, 0
    url, params = feed + "/TypedDataSet", {"$format": "json"}
    while url and (max_pages is None or page_no < max_pages):
        p = d / ("p%05d.json" % page_no)
        if p.exists():
            page = json.loads(p.read_text(encoding="utf-8"))
        else:
            page = http.get_json(url, params=params, timeout=180)
            p.write_text(json.dumps(page, ensure_ascii=False), encoding="utf-8")
        rows += len(page["value"])
        files.append(str(p))
        url, params, page_no = page.get("odata.nextLink"), None, page_no + 1
    return files, rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "zip").mkdir(exist_ok=True)
    items = _catalogue()
    (out_dir / "catalogue.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    if os.environ.get("CBS_LANGUAGE") != "all":
        items = [i for i in items if i.get("Language") == "nl"]
    rank = lambda i: (HEAD.index(i["Identifier"]) if i["Identifier"] in HEAD else len(HEAD), i["Identifier"])
    items.sort(key=rank)
    if limit is not None:
        items = [i for i in items if int(i.get("RecordCount") or 0) <= SAMPLE_ROWS and int(i.get("RecordCount") or 0) > 0][:limit]
    files, rows = [str(out_dir / "catalogue.json")], 0
    zips, fallback = 0, 0
    for it in items:
        ident, lang = it["Identifier"], it.get("Language") or "nl"
        dest = out_dir / "zip" / (ident + ".zip")
        if not dest.exists():
            try:
                http.download(ZIP % (lang, ident), dest, timeout=1800)
            except http.FetchError:
                f, n = _table(out_dir, ident, SAMPLE_PAGES if limit is not None else None)
                files += f
                rows += n
                fallback += 1
                continue
        files.append(str(dest))
        zips += 1
        rows += int(it.get("RecordCount") or 0)
    return {
        "files": files,
        "records": rows,
        "notes": "%d tables (%d bulk zips, %d via OData fallback), about %d catalogue records" % (len(items), zips, fallback, rows),
    }
