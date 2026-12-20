"""Fetch wto-stats: WTO statistics (services trade bulk datasets keyless; Time Series API with a free key).

Keyless bulk files at https://www.wto.org/english/res_e/statis_e/trade_datasets_e.htm :
  OECD-WTO_BATIS_data_BPM6-1.zip  Balanced bilateral trade in services (BaTIS), by reporter, partner, EBOPS item, year
  Tismos.zip                      Trade in Services by Mode of Supply (TiSMoS), plus FATS addendum, codes, methodology
  (old BPM5-based OECD-WTO_BATIS_data.zip is a superseded vintage and not fetched)
WTO Time Series API (https://apiportal.wto.org/, needs a free subscription key sent as Ocp-Apim-Subscription-Key):
  /timeseries/v1/indicators        indicator catalogue (merchandise and services trade, tariffs, trade policy)
  /timeseries/v1/data?i=<code>     data per indicator
The API part runs only when WTO_API_KEY is set; without it the keyless bulk files are fetched and the notes say so.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N data rows of the BaTIS bulk csv (read inside the remote zip with Range),
                the whole TiSMoS zip (6.5 MB), plus (with a key) N indicators
  limit=None -> downloads both zips whole (~1.0 GB for BaTIS BPM6) resumably, and with a key every indicator
"""

import json
from pathlib import Path

from ofd import config, http

BASE = "https://www.wto.org/english/res_e/statis_e/daily_update_e/"
BATIS = BASE + "OECD-WTO_BATIS_data_BPM6-1.zip"
TISMOS = BASE + "Tismos.zip"
API = "https://api.wto.org/timeseries/v1/"


def _api(key, path, params=None):
    return http.get_json(API + path, params=params, headers={"Ocp-Apim-Subscription-Key": key}, timeout=180)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    if limit is None:
        for url in (TISMOS, BATIS):
            dest = out_dir / url.rsplit("/", 1)[1]
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
    else:
        z = http.open_remote_zip(BATIS)
        member = [n for n in z.namelist() if n.endswith("_bulk.csv")][0]
        dest = out_dir / "sample_BATIS_bulk.csv"
        n = 0
        with z.open(member) as src, open(dest, "wb") as out:
            for line in src:
                out.write(line)
                n += 1
                if n > limit:
                    break
        records += n - 1
        files.append(str(dest))
        notes.append("BaTIS member %s is %d bytes" % (member, z.getinfo(member).file_size))
        dest = out_dir / "Tismos.zip"
        http.download(TISMOS, dest)
        files.append(str(dest))
    key = config.get("WTO_API_KEY")
    if not key:
        notes.append("WTO_API_KEY not set: Time Series API skipped (keyless bulk only)")
        return {"files": files, "records": records, "notes": "; ".join(notes)}
    cat = _api(key, "indicators", {"lang": 1})
    dest = out_dir / "indicators.json"
    dest.write_text(json.dumps(cat), encoding="utf-8")
    files.append(str(dest))
    for ind in cat if limit is None else cat[:limit]:
        code = ind["code"]
        dest = out_dir / "data" / (code + ".json")
        if dest.exists():
            continue
        dest.parent.mkdir(exist_ok=True)
        data = _api(
            key,
            "data",
            {
                "i": code,
                "r": "all",
                "p": "all",
                "ps": "all",
                "pc": "default",
                "spc": "false",
                "fmt": "json",
                "mode": "full",
                "dec": "default",
                "off": 0,
                "max": 1000000,
                "head": "H",
                "lang": 1,
                "meta": "false",
            },
        )
        dest.write_text(json.dumps(data), encoding="utf-8")
        files.append(str(dest))
        records += len(data.get("Dataset", []))
    return {"files": files, "records": records, "notes": "; ".join(notes)}
