"""Fetch world-bank-wdi: World Development Indicators (about 1,500 indicators, 265 economies, 1960-present).

Saved files:
  WDI_CSV.zip (full run)   official bulk zip: WDICSV.csv (wide, one row per country x indicator), WDISeries.csv
                           (indicator definitions), WDICountry.csv, WDIfootnote.csv, WDIcountry-series.csv, WDIseries-time.csv
  api/sources.json         the 71 World Bank databases in the same API (WGI, IDS, Findex, GFDD, ...)
  api/indicators_p{n}.json indicator catalogue with long definitions (source note, topic, organisation)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the indicator catalogue pages + the small zip members read by HTTP Range, and the
                first N MB of WDICSV.csv (no full zip download)
  limit=None -> the whole WDI_CSV.zip (~283 MB) plus the API catalogue; resumable
"""

import json
from pathlib import Path

from ofd import http

ZIP = "https://databankfiles.worldbank.org/public/ddpext_download/WDI_CSV.zip"
API = "https://api.worldbank.org/v2"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "api").mkdir(parents=True, exist_ok=True)
    files, nbytes, records = [], 0, 0

    src = http.get_json(API + "/sources", params={"format": "json", "per_page": 500})
    p = out_dir / "api" / "sources.json"
    p.write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")
    files.append(str(p))

    page = 1
    while True:
        data = http.get_json(API + "/indicator", params={"format": "json", "per_page": 1000, "page": page, "source": 2})
        p = out_dir / "api" / ("indicators_p%d.json" % page)
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        files.append(str(p))
        records += len(data[1])
        if page >= int(data[0]["pages"]) or (limit is not None and page >= 1):
            break
        page += 1

    if limit is None:
        dest = out_dir / "WDI_CSV.zip"
        if not dest.exists():
            http.download(ZIP, dest, timeout=600)
        files.append(str(dest))
        nbytes = dest.stat().st_size
    else:
        z = http.open_remote_zip(ZIP)
        for info in z.infolist():
            dest = out_dir / "zip" / info.filename
            dest.parent.mkdir(exist_ok=True)
            cap = max(1, int(limit)) * 1_000_000
            if info.file_size > 8_000_000:  # WDICSV.csv, WDIfootnote.csv: take the first N MB only
                if info.filename != "WDICSV.csv":
                    continue
                with z.open(info) as fh:
                    buf = fh.read(cap)
                buf = buf[: buf.rfind(b"\n") + 1]
            else:
                buf = z.read(info)
            dest.write_bytes(buf)
            files.append(str(dest))
            nbytes += len(buf)
    return {"files": files, "records": records, "notes": "%d indicators catalogued; %d bytes of data files" % (records, nbytes)}
