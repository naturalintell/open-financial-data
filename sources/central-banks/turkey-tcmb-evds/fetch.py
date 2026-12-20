"""Fetch turkey-tcmb-evds: CBRT Electronic Data Delivery System (EVDS3) time series. Needs a free EVDS API key.

EVDS2 (evds2.tcmb.gov.tr) now redirects to EVDS3; the web-service grammar kept its path-joined parameters but moved to
https://evds3.tcmb.gov.tr/igmevdsms-dis/ (checked against the maintained community client fatihmete/evds v0.4.0, MIT).
The key is sent in the `key` HTTP header; without it every route answers 403 "Required request header 'key' is not present".

  GET <base>categories/type=json                                  main categories
  GET <base>datagroups/mode=0&code=&type=json                     every datagroup (mode=2&code=<category id> per category)
  GET <base>serieList/type=json&code=<datagroup code, bie_xxx>    series of a datagroup
  GET <base>series=<A-B-C>&startDate=dd-mm-yyyy&endDate=dd-mm-yyyy&type=json   observations (note: no slash before series=)
Not run live here (no key); written against the client above and the EVDS documentation.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N datagroups, first 5 series of each, 2020 onward
  limit=None -> every series of every datagroup, full history; one JSON per datagroup; resumable
"""

import datetime as dt
import json
from pathlib import Path

from ofd import config, http

B = "https://evds3.tcmb.gov.tr/igmevdsms-dis/"


def fetch(out_dir, limit=None):
    key = config.require(
        "EVDS_API_KEY", "Free EVDS key: register at https://evds3.tcmb.gov.tr, open Profilim (My profile), press the API key copy button"
    )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    hdr = {"key": key}
    groups = http.get_json(B + "datagroups/mode=0&code=&type=json", headers=hdr)
    if not groups:  # EVDS3 can answer empty for the all-groups call: walk the main categories instead
        groups = []
        for c in http.get_json(B + "categories/type=json", headers=hdr):
            groups.extend(http.get_json("%sdatagroups/mode=2&code=%s&type=json" % (B, c["CATEGORY_ID"]), headers=hdr) or [])
    (out_dir / "datagroups.json").write_text(json.dumps(groups, ensure_ascii=False))
    files, n = [str(out_dir / "datagroups.json")], 0
    today = dt.date.today().strftime("%d-%m-%Y")
    start = "01-01-2020" if limit is not None else "01-01-1950"
    for g in groups[:limit] if limit is not None else groups:
        code = g["DATAGROUP_CODE"]
        dest = out_dir / "groups" / (code + ".json")
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        series = http.get_json(B + "serieList/type=json&code=" + code, headers=hdr) or []
        names = [s["SERIE_CODE"] for s in series]
        if limit is not None:
            names = names[:5]
        rows = []
        for i in range(0, len(names), 20):
            batch = "-".join(names[i : i + 20])
            d = http.get_json("%sseries=%s&startDate=%s&endDate=%s&type=json" % (B, batch, start, today), headers=hdr, timeout=180)
            rows.extend((d or {}).get("items", []))
        dest.parent.mkdir(exist_ok=True)
        dest.write_text(json.dumps({"group": code, "series": series, "items": rows}, ensure_ascii=False))
        files.append(str(dest))
        n += len(rows)
    return {"files": files, "records": n, "notes": "%d datagroups" % len(groups)}
