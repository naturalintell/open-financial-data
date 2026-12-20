"""Fetch spain-borme: BORME (Boletin Oficial del Registro Mercantil), Spain's commercial-register gazette.

The BOE open-data API (https://www.boe.es/datosabiertos/api/borme/sumario/YYYYMMDD) lists, for each
publication day, the items of the bulletin: section A (registry acts per province: incorporations,
appointments and resignations of directors, capital changes, mergers, dissolutions), section B (other
company announcements) and section C (notices: meetings, mergers, capital reductions, annual-accounts
related announcements). Every item has a url_xml with the structured full text.

Output: borme/YYYY/MM/<yyyymmdd>_sumario.json and borme/YYYY/MM/<identifier>.xml per item.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest bulletin items (XML), walking back from today over weekdays
  limit=None -> every weekday since 2009-01-02 (resumable: existing files skipped)
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

API = "https://www.boe.es/datosabiertos/api/borme/sumario/%s"
START = dt.date(2009, 1, 2)  # structured XML starts with the 2009 BORME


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
        if day.weekday() < 5:
            ymd = day.strftime("%Y%m%d")
            sub = out_dir / "borme" / ("%04d" % day.year) / ("%02d" % day.month)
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
                    files.append(str(dest))
                    n += 1
            except http.FetchError as e:
                if e.status not in (404, 400):  # no bulletin that day (public holiday)
                    raise
        day -= dt.timedelta(days=1)
    return {"files": files[:20], "records": n, "notes": "%d XML items from %d bulletin days" % (n, days)}
