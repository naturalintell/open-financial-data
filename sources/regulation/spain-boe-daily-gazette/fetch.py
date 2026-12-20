"""Fetch spain-boe-daily-gazette: the Boletin Oficial del Estado (BOE), Spain's daily official gazette, from the BOE open data API.

The BOE open-data API (https://www.boe.es/datosabiertos/api/boe/sumario/YYYYMMDD, keyless) lists for each publication day every
item of the bulletin: section I (laws and general provisions), II (appointments, competitions), III (other provisions: ministry
resolutions, CNMV, Banco de Espana and DGSFP decisions, subsidies, collective agreements), IV (justice administration),
V (announcements: public tenders, notices, insolvency and company notices) and the Tribunal Constitucional. Each item carries a
url_xml with the structured full text. The consolidated legislation database is a different source (spain-boe-legislation).

Output: boe/YYYY/MM/<yyyymmdd>_sumario.json and boe/YYYY/MM/<identifier>.xml per item.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest items (XML), walking back from today over days (the sumario JSON is saved too)
  limit=None -> every day from today back to 1965-01-01 (resumable: existing files skipped)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://www.boe.es/datosabiertos/api/boe/sumario/%s"
START = dt.date(1965, 1, 1)


def _items(node, out):
    if isinstance(node, dict):
        if node.get("url_xml"):
            out.append(node)
        for v in node.values():
            _items(v, out)
    elif isinstance(node, list):
        for v in node:
            _items(v, out)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    day = dt.date.today()
    files, n, days = [], 0, 0
    while day >= START and (limit is None or n < limit):
        ymd = day.strftime("%Y%m%d")
        sub = out_dir / "boe" / ("%04d" % day.year) / ("%02d" % day.month)
        sumf = sub / (ymd + "_sumario.json")
        try:
            if sumf.exists():
                d = json.loads(sumf.read_text(encoding="utf-8"))
            else:
                d = http.get_json(API % ymd, headers={"Accept": "application/json"})
                sub.mkdir(parents=True, exist_ok=True)
                sumf.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
            items = _items(d, [])
            days += 1
            for it in items:
                if limit is not None and n >= limit:
                    break
                dest = sub / (it["identificador"] + ".xml")
                if not dest.exists():
                    http.download(it["url_xml"], dest, retries=2)
                if len(files) < 20:
                    files.append(str(dest))
                n += 1
        except http.FetchError as e:
            if e.status not in (404, 400):  # no bulletin that day
                raise
        day -= dt.timedelta(days=1)
    return {"files": files, "records": n, "notes": "%d XML items from %d bulletin days" % (n, days)}
