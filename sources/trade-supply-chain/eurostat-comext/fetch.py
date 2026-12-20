"""Fetch eurostat-comext: Eurostat Comext, EU external and intra-EU trade in goods by product (CN8) and partner.

Two routes, both keyless:
  bulk  https://ec.europa.eu/eurostat/api/dissemination/files?file=comext/COMEXT_DATA/PRODUCTS/full_v2_YYYYMM.7z
        one 7z per month from 2002-01, ~25-45 MB compressed, ~330-390 MB of CSV inside (REPORTER, PARTNER, PRODUCT_NC,
        PRODUCT_SITC, PRODUCT_CPA21, PRODUCT_BEC, FLOW, STAT_PROCEDURE, SUPPL_UNIT, PERIOD, VALUE_EUR, VALUE_NAC,
        QUANTITY_KG, QUANTITY_SUPPL_UNIT). The 7z container needs a 7z extractor (7z, bsdtar, py7zr) at parse time.
  SDMX  https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/data/ds-045409/... (TSV): for small slices.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N SDMX slices (reporter x partner x month, all CN products, imports) written as TSV,
                plus the first 1 MB of the newest monthly 7z to prove the bulk route serves it (not decodable alone).
  limit=None -> every monthly 7z from 2002-01 to the newest published month (resumable: existing files are skipped).
"""

import datetime as dt
from pathlib import Path

from ofd import http

FILES = "https://ec.europa.eu/eurostat/api/dissemination/files"
SDMX = "https://ec.europa.eu/eurostat/api/comext/dissemination/sdmx/2.1/data/ds-045409/M.%s.%s..%s.VALUE_IN_EUROS"
FIRST = (2002, 1)
SLICES = [("FR", "CN"), ("DE", "US"), ("IT", "RU"), ("NL", "GB"), ("ES", "BR"), ("PL", "TR")]


def _month_url(y, m):
    return FILES + "?file=comext%%2FCOMEXT_DATA%%2FPRODUCTS%%2Ffull_v2_%04d%02d.7z" % (y, m)


def _months_back():
    today = dt.date.today()
    y, m = today.year, today.month
    while (y, m) >= FIRST:
        yield y, m
        m -= 1
        if m == 0:
            y, m = y - 1, 12


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    if limit is not None:
        # newest published month: probe back from today (404 = not yet published)
        newest = None
        for y, m in _months_back():
            try:
                http.get(_month_url(y, m), max_bytes=1, retries=0)
                newest = (y, m)
                break
            except http.FetchError as e:
                if e.status != 404:
                    raise
        if newest:
            y, m = newest
            dest = out_dir / ("full_v2_%04d%02d.7z.head" % (y, m))
            http.download(_month_url(y, m), dest, max_bytes=1 << 20)
            files.append(str(dest))
            notes.append("bulk route live: newest month %04d-%02d" % (y, m))
        y, m = newest or (2023, 1)
        for rep, par in SLICES[: max(1, min(limit, len(SLICES)))]:
            period = "%04d-%02d" % (y, m)
            text = http.get_text(SDMX % (rep, par, "1"), params={"startPeriod": period, "endPeriod": period, "format": "TSV"}, timeout=120)
            dest = out_dir / ("sdmx_%s_%s_%s_imports.tsv" % (rep, par, period))
            dest.write_text(text, encoding="utf-8")
            files.append(str(dest))
            records += max(0, text.count("\n") - 1)
        return {"files": files, "records": records, "notes": "; ".join(notes) + "; records = SDMX series rows"}
    n = 0
    for y, m in _months_back():
        dest = out_dir / ("full_v2_%04d%02d.7z" % (y, m))
        if dest.exists():
            files.append(str(dest))
            n += 1
            continue
        try:
            http.download(_month_url(y, m), dest, timeout=300)
        except http.FetchError as e:
            if e.status == 404:  # month not yet published
                continue
            raise
        files.append(str(dest))
        n += 1
    return {"files": files[:20], "records": 0, "notes": "%d monthly 7z files" % n}
