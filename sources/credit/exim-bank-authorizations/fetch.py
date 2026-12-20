"""Fetch exim-bank-authorizations: EXIM (US Export-Import Bank) authorizations since 10/01/2006.

EXIM's open-data catalogue (https://img.exim.gov/s3fs-public/dataset/vbhv-d8am/data.json, DCAT) lists the current CSV of every
authorization (loan, guarantee, insurance, working-capital guarantee) with borrower, exporter, country, product, programme,
authorized amount and the fiscal-quarter stamp. The CSV file name changes every quarter, so the URL is read from the catalogue.

  limit=N    -> sample mode: the first N MB of the CSV (http.download with max_bytes)
  limit=None -> the whole CSV plus the data-dictionary PDF
"""

from pathlib import Path

from ofd import http

CATALOG = "https://img.exim.gov/s3fs-public/dataset/vbhv-d8am/data.json"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cat = http.get_json(CATALOG)
    urls = [d.get("downloadURL") for ds in cat["dataset"] for d in ds.get("distribution", []) if d.get("downloadURL")]
    csvs = [u for u in urls if u.lower().endswith(".csv")]
    pdfs = [u for u in urls if u.lower().endswith(".pdf")]
    if not csvs:
        raise RuntimeError("no CSV distribution in the EXIM catalogue")
    files = []
    name = csvs[0].rsplit("/", 1)[1]
    if limit is not None:
        dest = out_dir / (name + ".sample.csv")
        http.download(csvs[0], dest, max_bytes=max(1, limit) * 1_000_000)
    else:
        dest = out_dir / name
        http.download(csvs[0], dest, timeout=300)
        for p in pdfs:
            pd = out_dir / p.rsplit("/", 1)[1]
            http.download(p, pd)
            files.append(str(pd))
    files.insert(0, str(dest))
    with open(dest, "rb") as fh:
        records = sum(chunk.count(b"\n") for chunk in iter(lambda: fh.read(1 << 22), b"")) - 1
    return {"files": files, "records": records, "notes": "CSV from " + csvs[0]}
