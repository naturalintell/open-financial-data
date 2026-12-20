"""Fetch statcan-international-merchandise-trade: Statistics Canada international merchandise trade cubes (CIMT).

Statistics Canada Web Data Service (keyless):
  https://www150.statcan.gc.ca/t1/wds/rest/getFullTableDownloadCSV/<productId>/en  -> {"object": "<zip url>"}
  the zip holds <productId>.csv (long format: REF_DATE, GEO, DGUID, labels, UOM, VALUE, STATUS, SYMBOL, ...) and
  <productId>_MetaData.csv (dimension and footnote definitions).

TABLES are the 'Canadian International Merchandise Trade' cubes that carry customs-based values, counts or weights by
HS commodity, partner, province, mode of transport, FTA, industry and importer/exporter characteristics, plus services.
The ids are current product ids at the time of writing; the cube list is
https://www150.statcan.gc.ca/t1/wds/rest/getAllCubesListLite (retired cubes get the 'inactive' suffix).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N data rows of each of the first 3 tables, read in the remote zip with Range
                requests, plus each table's whole MetaData.csv
  limit=None -> downloads every zip in TABLES (~1.8 GB zipped, ~66 GB of CSV), resumable (existing files skipped)
"""

from pathlib import Path

from ofd import http

WDS = "https://www150.statcan.gc.ca/t1/wds/rest/getFullTableDownloadCSV/%d/en"
TABLES = {
    12100011: "Merchandise trade for all countries and by principal trading partners, monthly",
    12100163: "Merchandise trade by commodity (HS sections/chapters), monthly",
    12100099: "Merchandise imports and exports by HS section, Canada/provinces",
    12100175: "Merchandise trade by province, commodity and principal trading partners, monthly",
    12100174: "Merchandise trade by free trade agreement and by commodity, monthly",
    12100177: "Merchandise trade by mode of transport, monthly",
    12100178: "Imports by country of origin and country of export, monthly",
    12100182: "Total exports, domestic exports and re-exports by country of destination and commodity, monthly",
    12100176: "Merchandise trade by industry, monthly",
    12100173: "Trade by province and country and product section, annual",
    12100171: "Trade by country and product section, annual",
    12100143: "Merchandise trade by Broad Economic Categories and top sixty partners",
    12100144: "International trade in services, monthly",
    12100161: "Exports and imports of goods and services, quarterly, NAPCS 2022",
}


def _zip_url(pid):
    return http.get_json(WDS % pid)["object"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    pids = list(TABLES)
    if limit is not None:
        pids = pids[:3]
    for pid in pids:
        url = _zip_url(pid)
        if limit is None:
            dest = out_dir / ("%d-eng.zip" % pid)
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
            continue
        z = http.open_remote_zip(url)
        for name in z.namelist():
            dest = out_dir / name
            if name.endswith("_MetaData.csv"):
                dest.write_bytes(z.read(name))
            else:
                n = 0
                with z.open(name) as src, open(dest, "wb") as out:
                    for line in src:
                        out.write(line)
                        n += 1
                        if n > limit:
                            break
                records += n - 1
                notes.append("%d: %s (%d bytes in zip)" % (pid, TABLES[pid][:50], z.getinfo(name).file_size))
            files.append(str(dest))
    return {"files": files, "records": records, "notes": "; ".join(notes)}
