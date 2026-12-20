"""Fetch entsoe-transparency: ENTSO-E Transparency Platform (European electricity market data).

REST API: https://web-api.tp.entsoe.eu/api  (documentation: https://documenter.getpostman.com/view/7009892/2s93JtP3F6)
Requires a free security token (ENTSOE_API_KEY) - a person must register once; see source.json manual_setup.
Responses are XML (IEC 62325 market documents); large queries come back as zip.

Datasets fetched, per bidding zone (EIC code) and per day / month window:
  A44  day-ahead prices (documentType=A44)
  A65  actual total load (processType A16)
  A75  actual generation per production type (processType A16)
  A69  wind and solar forecast (processType A01)
  A11  cross-border physical flows (documentType A11, in/out domain pairs)
Zones list below covers the main EU/GB/Nordic bidding zones; add more from the EIC list in the API manual.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent days for every dataset and zone
  limit=None -> month-by-month windows from 2015-01 to today for every dataset and zone (resumable)
"""

import datetime as dt
from pathlib import Path

from ofd import config, http

BASE = "https://web-api.tp.entsoe.eu/api"
ZONES = {
    "DE_LU": "10Y1001A1001A82H",
    "FR": "10YFR-RTE------C",
    "GB": "10YGB----------A",
    "NL": "10YNL----------L",
    "ES": "10YES-REE------0",
    "IT_NORD": "10Y1001A1001A73I",
    "PL": "10YPL-AREA-----S",
    "AT": "10YAT-APG------L",
    "BE": "10YBE----------2",
    "CH": "10YCH-SWISSGRIDZ",
    "NO_1": "10YNO-1--------2",
    "SE_3": "10Y1001A1001A46L",
    "DK_1": "10YDK-1--------W",
    "FI": "10YFI-1--------U",
    "CZ": "10YCZ-CEPS-----N",
    "HU": "10YHU-MAVIR----U",
}
# name -> params (besides periodStart/periodEnd/securityToken); {z} is the zone EIC
DATASETS = {
    "day_ahead_prices": {"documentType": "A44", "in_Domain": "{z}", "out_Domain": "{z}"},
    "actual_load": {"documentType": "A65", "processType": "A16", "outBiddingZone_Domain": "{z}"},
    "actual_generation": {"documentType": "A75", "processType": "A16", "in_Domain": "{z}"},
    "wind_solar_forecast": {"documentType": "A69", "processType": "A01", "in_Domain": "{z}"},
}
START = dt.date(2015, 1, 1)


def _fmt(d):
    return d.strftime("%Y%m%d0000")


def _windows(limit):
    today = dt.date.today()
    if limit is not None:
        for i in range(limit):
            end = today - dt.timedelta(days=i)
            yield end - dt.timedelta(days=1), end
        return
    cur = dt.date(today.year, today.month, 1)
    end = today
    while end > START:
        yield cur, end
        end = cur
        cur = (cur - dt.timedelta(days=1)).replace(day=1)


def fetch(out_dir, limit=None):
    token = config.require(
        "ENTSOE_API_KEY",
        "Free token: register at https://transparency.entsoe.eu/ then email transparency@entsoe.eu to request RESTful API access; token appears under My Account Settings.",
    )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, nbytes = [], 0
    for ds, tmpl in DATASETS.items():
        for zname, eic in ZONES.items():
            for start, end in _windows(limit):
                dest = out_dir / ds / zname / ("%s_%s.xml" % (start.strftime("%Y%m%d"), end.strftime("%Y%m%d")))
                if not dest.exists():
                    params = {k: v.replace("{z}", eic) for k, v in tmpl.items()}
                    params.update({"periodStart": _fmt(start), "periodEnd": _fmt(end), "securityToken": token})
                    try:
                        r = http.get(BASE, params=params, retries=3, timeout=120)
                    except http.FetchError as e:
                        if e.status in (400, 404):  # no data for this window / zone
                            continue
                        raise
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(r.content)
                files.append(str(dest))
                nbytes += dest.stat().st_size
    return {"files": files[:40], "records": len(files), "notes": "%d XML files, %d bytes" % (len(files), nbytes)}
