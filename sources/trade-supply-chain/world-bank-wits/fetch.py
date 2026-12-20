"""Fetch world-bank-wits: World Bank WITS (World Integrated Trade Solution) trade and tariff summary statistics.

Keyless SDMX 2.1 REST API: https://wits.worldbank.org/API/V1/SDMX/V21/datasource/<source>/reporter/<iso3>/year/<yyyy>/
partner/all/product/all/indicator/<code>   (XML, StructureSpecificData; one request per reporter x year x indicator,
because year=all with partner=all is rejected as too large). Sources and indicators fetched:
  tradestats-trade   MPRT-TRD-VL (imports, US$ thousand) and XPRT-TRD-VL (exports) by partner and product group
  tradestats-tariff  MFN-WGHTD-AVRG (MFN weighted average tariff) and AHS-WGHTD-AVRG (effectively applied) by partner/product group
Country lists (reporters, partners, groups) come from /API/V1/wits/datasource/<source>/country/ALL.
The detailed TRAINS tariff-line source ("trn") returns HTTP 403 for anonymous API calls and is not fetched.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N requests (USA 2020 then more reporters, in indicator order)
  limit=None -> every reporter x year (2024..1988) x indicator, resumable (existing files skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://wits.worldbank.org/API/V1/"
SDMX = BASE + "SDMX/V21/datasource/%s/reporter/%s/year/%s/partner/all/product/all/indicator/%s"
INDICATORS = [
    ("tradestats-trade", "MPRT-TRD-VL"),
    ("tradestats-trade", "XPRT-TRD-VL"),
    ("tradestats-tariff", "MFN-WGHTD-AVRG"),
    ("tradestats-tariff", "AHS-WGHTD-AVRG"),
]
YEARS = list(range(2024, 1987, -1))
SAMPLE_REPORTERS = ["usa", "deu", "chn", "jpn", "gbr"]


def _reporters(out_dir):
    dest = out_dir / "countries_tradestats-trade.xml"
    text = http.get_text(BASE + "wits/datasource/tradestats-trade/country/ALL")
    dest.write_text(text, encoding="utf-8")
    out = []
    for m in re.finditer(
        r'<wits:country countrycode="[^"]*" isreporter="1" ispartner="\d" isgroup="No"[^>]*>\s*<wits:iso3Code>(\w+)</wits:iso3Code>', text
    ):
        out.append(m.group(1).lower())
    return dest, out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)
    cdest, reporters = _reporters(out_dir)
    files, requests, records = [str(cdest)], 0, 0
    for src in ("tradestats-trade", "tradestats-tariff"):
        dest = out_dir / ("indicators_%s.xml" % src)
        dest.write_text(http.get_text(BASE + "wits/datasource/%s/indicator/ALL" % src), encoding="utf-8")
        files.append(str(dest))
    plan = [(r, y, s, i) for y in YEARS for r in reporters for (s, i) in INDICATORS]
    if limit is not None:
        plan = [(r, 2020, s, i) for r in SAMPLE_REPORTERS for (s, i) in INDICATORS]
        plan = plan[:limit]
    for rep, year, src, ind in plan:
        dest = out_dir / "data" / ("%s_%s_%s.xml" % (rep, year, ind))
        if dest.exists():
            continue
        try:
            body = http.get(SDMX % (src, rep, year, ind), timeout=180).text
        except http.FetchError as e:
            if e.status in (400, 403, 404):  # no data for this reporter/year/indicator
                continue
            raise
        requests += 1
        if "<Obs " not in body:
            continue
        dest.write_text(body, encoding="utf-8")
        files.append(str(dest))
        records += body.count("<Obs ")
    return {"files": files[:40], "records": records, "notes": "%d data requests" % requests}
