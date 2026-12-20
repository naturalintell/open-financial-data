"""Fetch destatis-genesis: Destatis (German Federal Statistical Office) GENESIS-Online web service, REST 2020 (www-genesis.destatis.de).

~ 20,000 tables: national accounts (volkswirtschaftliche Gesamtrechnungen), prices (CPI), labour, industry, trade, public finance, population.
Needs a free registered account (user name + password, or an API token as user name with an empty password); see manual_setup.
Endpoints (POST form data, credentials in the headers `username` and `password`):
  catalogue/tables?selection=*&area=all&pagelength=2500&language=en    table catalogue (code, content, time span)
  data/tablefile?name={code}&area=all&format=ffcsv&language=en        the table as flat CSV (ffcsv)
Saved files: catalogue/tables_{n}.json, data/{code}.csv, data/_failed.txt

fetch(out_dir, limit=None)
  limit=N    -> sample: first N catalogue tables (price/GDP selections first), tables truncated by the service (area=all)
  limit=None -> whole catalogue, every table (large ones may need the asynchronous job endpoints, noted in failures), resumable
"""

import json
import time
from pathlib import Path

from ofd import config, http

BASE = "https://genesis.destatis.de/genesisWS/rest/2020"  # www-genesis.destatis.de now answers 307 (POST body is lost)


def _post(path, headers, **form):
    return http.request("%s/%s" % (BASE, path), data=form, method="POST", headers=headers, timeout=600)


def fetch(out_dir, limit=None):
    user = config.require(
        "GENESIS_USER",
        "Free account: https://www-genesis.destatis.de/genesis/online > Registration; use the user name here (or an API token)",
    )
    pw = config.get("GENESIS_PASSWORD", "") or ""
    headers = {"username": user, "password": pw}
    out_dir = Path(out_dir)
    for sub in ("catalogue", "data"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    catalogue_rows = []

    def list_tables(prefix, depth=0):
        """Table codes starting with prefix. The API returns at most 2,500 per call, so a full page is split by next character."""
        page = 2500 if limit is None else max(limit, 1)
        r = _post("catalogue/tables", headers, selection=prefix + "*", area="all", pagelength=page, language="en")
        d = r.json()
        if isinstance(d, dict) and d.get("Type") == "ERROR":
            raise RuntimeError("GENESIS error: %s" % str(d.get("Content"))[:200])
        rows = d.get("List", []) if isinstance(d, dict) else []
        if limit is None and len(rows) >= page and depth < 6:
            out = []
            for ch in "0123456789":
                out += list_tables(prefix + ch, depth + 1)
                time.sleep(0.3)
            return out
        catalogue_rows.extend(rows)
        return [t["Code"] for t in rows]

    codes = list(dict.fromkeys(list_tables("")))
    (out_dir / "catalogue" / "tables_0.json").write_text(json.dumps(catalogue_rows, ensure_ascii=False), encoding="utf-8")
    if not codes:
        raise RuntimeError("no tables returned (credentials rejected or API changed?)")
    if limit:
        codes = codes[:limit]
    files, failed, rows = [str(out_dir / "catalogue" / "tables_0.json")], [], 0
    for c in codes:
        dest = out_dir / "data" / (c + ".csv")
        if dest.exists() and not limit:
            files.append(str(dest))
            continue
        try:
            rr = _post("data/tablefile", headers, name=c, area="all", format="ffcsv", language="en")
            if rr.content[:1] == b"{" and b'"Type"' in rr.content[:300]:  # JSON error body (e.g. table too large for a synchronous call)
                raise http.FetchError(rr.content[:150].decode("utf-8", "replace"))
            dest.write_bytes(rr.content)
        except http.FetchError as e:
            failed.append("%s\t%s" % (c, str(e)[:150]))
            continue
        files.append(str(dest))
        rows += dest.read_bytes().count(b"\n")
        time.sleep(0.3)
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {"files": files, "records": rows, "notes": "%d tables, %d rows, %d failures" % (len(codes), rows, len(failed))}
