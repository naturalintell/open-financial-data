"""Fetch wqp-water-quality-portal: Water Quality Portal (USGS NWIS + EPA WQX + USDA STORET) sample results and stations.

Keyless REST service at https://www.waterqualitydata.us/data/. Result rows (narrowResult profile, one row per
measurement: site, date, characteristic, value, unit, method, lab) are partitioned by US state and calendar year and
saved as zipped CSV; monitoring-location (Station) tables are saved per state.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: Vermont 2020, first ~N rows of the Result CSV (streamed, cut on a line boundary)
                plus the first ~N Station rows
  limit=None -> every state x year 1950..current as Result zips and one Station zip per state (resumable);
                a state-year that times out is retried month by month
"""

import datetime
from pathlib import Path

from ofd import http

BASE = "https://www.waterqualitydata.us/data/"
STATES = (
    "01 02 04 05 06 08 09 10 11 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 "
    "38 39 40 41 42 44 45 46 47 48 49 50 51 53 54 55 56 60 66 69 72 78"
).split()
FIRST_YEAR = 1950


def _result_params(state, d0, d1, zipped):
    return {
        "statecode": "US:" + state,
        "startDateLo": d0.strftime("%m-%d-%Y"),
        "startDateHi": d1.strftime("%m-%d-%Y"),
        "mimeType": "csv",
        "zip": "yes" if zipped else "no",
        "dataProfile": "narrowResult",
    }


def _head_to_file(url, params, dest, max_bytes):
    r = http.get(url, params=params, max_bytes=max_bytes, timeout=120)
    data = r.content
    if r.truncated and b"\n" in data:
        data = data[: data.rfind(b"\n") + 1]
    dest.write_bytes(data)
    return max(0, data.count(b"\n") - 1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is not None:
        p = _result_params("50", datetime.date(2020, 1, 1), datetime.date(2020, 12, 31), False)
        dest = out_dir / "result_VT_2020_head.csv"
        rows += _head_to_file(BASE + "Result/search", p, dest, limit * 700)
        files.append(str(dest))
        sp = {"statecode": "US:50", "mimeType": "csv", "zip": "no"}
        dest = out_dir / "station_VT_head.csv"
        rows += _head_to_file(BASE + "Station/search", sp, dest, limit * 400)
        files.append(str(dest))
        return {"files": files, "records": rows, "notes": "Vermont 2020 results and Vermont stations, truncated"}
    last = datetime.date.today().year
    for st in STATES:
        dest = out_dir / "station" / ("station_%s.zip" % st)
        if not dest.exists():
            http.download(BASE + "Station/search", dest, params={"statecode": "US:" + st, "mimeType": "csv", "zip": "yes"})
        files.append(str(dest))
        for year in range(FIRST_YEAR, last + 1):
            dest = out_dir / "result" / st / ("result_%s_%d.zip" % (st, year))
            if dest.exists():
                files.append(str(dest))
                continue
            try:
                http.download(
                    BASE + "Result/search", dest, params=_result_params(st, datetime.date(year, 1, 1), datetime.date(year, 12, 31), True)
                )
            except http.FetchError:
                for m in range(1, 13):  # retry by month
                    end = datetime.date(year + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)
                    md = out_dir / "result" / st / ("result_%s_%d_%02d.zip" % (st, year, m))
                    if not md.exists():
                        http.download(BASE + "Result/search", md, params=_result_params(st, datetime.date(year, m, 1), end, True))
                    files.append(str(md))
                continue
            files.append(str(dest))
    return {"files": files[:20], "records": len(files), "notes": "%d zip files written" % len(files)}
