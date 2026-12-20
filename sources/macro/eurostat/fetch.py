"""Fetch eurostat: the Eurostat dissemination database (about 7,650 datasets: national accounts, HICP, labour, trade, finance,
government finance, regional, ...), keyless.

The 'files?file=data/X.tsv.gz' bulk route currently redirects to an internal address, so the fetcher uses the SDMX 2.1 REST data
endpoint with format=TSV&compressed=true, which returns the same wide gzip TSV the old bulk files had (one row per series, one column per
period). Saved files:
  toc.txt                      the table of contents (code, title, last update, period range, number of values)
  data/{code}.tsv.gz           one gzip TSV per dataset, as served

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N datasets of a fixed priority list (nama_10_gdp, une_rt_m, ei_mfir_m, ...) then smallest first
  limit=None -> every dataset, whole, in the same order. Resumable (existing files skipped). Datasets with up to ~500 M values
                stream synchronously and can take many minutes each; failures are logged to data/_failed.txt and the run goes on.
"""

import csv
import io
import time
from pathlib import Path

from ofd import http

TOC = "https://ec.europa.eu/eurostat/api/dissemination/catalogue/toc/txt?lang=en"
DATA = "https://ec.europa.eu/eurostat/api/dissemination/sdmx/2.1/data/%s"
PRIORITY = ["nama_10_gdp", "une_rt_m", "ei_mfir_m", "gov_10dd_edpt1", "irt_st_m", "prc_hicp_midx", "ei_bsin_m_r2", "bop_c6_m"]


def _datasets(out_dir):
    text = http.get_text(TOC, timeout=180)
    (out_dir / "toc.txt").write_text(text, encoding="utf-8")
    rows = csv.reader(io.StringIO(text), delimiter="\t")
    next(rows)
    found = {}
    for r in rows:  # a dataset appears once per folder it is filed under: de-duplicate by code
        if len(r) >= 8 and r[2] in ("dataset", "table"):
            found[r[1]] = int(r[7]) if r[7].strip().isdigit() else 0
    if not found:
        raise RuntimeError("no datasets parsed from the Eurostat TOC (format changed?)")
    key = lambda c: (PRIORITY.index(c) if c in PRIORITY else len(PRIORITY), found[c], c)
    return sorted(found, key=key), found


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    codes, sizes = _datasets(out_dir)
    chosen = codes if limit is None else codes[:limit]
    files, nbytes, values, failed = [str(out_dir / "toc.txt")], 0, 0, []
    for code in chosen:
        dest = out_dir / "data" / (code + ".tsv.gz")
        if not dest.exists():
            try:
                http.download(DATA % code, dest, params={"format": "TSV", "compressed": "true"}, timeout=1800, resume=False)
            except http.FetchError as e:
                failed.append("%s\t%s" % (code, e))
                continue
            time.sleep(0.5)
        files.append(str(dest))
        nbytes += dest.stat().st_size
        values += sizes[code]
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {
        "files": files,
        "records": values,
        "notes": "%d of %d datasets (%d failed), %d gz bytes, %d values per TOC"
        % (len(chosen) - len(failed), len(codes), len(failed), nbytes, values),
    }
