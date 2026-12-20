"""Fetch ine-spain-tempus: Spain's Instituto Nacional de Estadistica (INE) TEMPUS3 / INEbase web service, keyless JSON.

Endpoints (English labels): OPERACIONES_DISPONIBLES (about 166 statistical operations: CPI, labour force survey EPA,
quarterly national accounts CNTR, industrial production, retail, housing prices, population ...), TABLAS_OPERACION/{op},
DATOS_TABLA/{tableId} (every series of the table with all observations).
Saved files:
  operations.json              all statistical operations
  tables/{op}.json             tables of an operation
  data/{op}/{tableId}.json     series and observations of a table (tip=A: readable names, units)
  data/_failed.txt             tables that errored

fetch(out_dir, limit=None)
  limit=N    -> sample: tables from the priority operations (IPC, EPA, CNTR, IPI ...), the last 3 observations of each series, N tables
  limit=None -> all operations, all tables, all observations; resumable by file
"""

import json
import socket
import time
from pathlib import Path

from ofd import http

_ga = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: [r for r in _ga(*a, **k) if r[0] == socket.AF_INET] or _ga(*a, **k)

BASE = "https://servicios.ine.es/wstempus/js/EN"
PRIORITY = ["IPC", "EPA", "CNTR", "IPI", "ICM", "ETCL", "IPV", "PIB", "BP", "EPFH"]
SAMPLE_NULT = 3


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "tables").mkdir(parents=True, exist_ok=True)
    ops = http.get_json(BASE + "/OPERACIONES_DISPONIBLES", timeout=120)
    if not ops:
        raise RuntimeError("INE operation list empty (API changed?)")
    (out_dir / "operations.json").write_text(json.dumps(ops, ensure_ascii=False), encoding="utf-8")
    codes = [o["Codigo"] for o in ops if o.get("Codigo")]
    codes.sort(key=lambda c: (PRIORITY.index(c) if c in PRIORITY else 99, c))
    files, failed, n_tables, n_series = [str(out_dir / "operations.json")], [], 0, 0
    for op in codes:
        if limit is not None and n_tables >= limit:
            break
        tpath = out_dir / "tables" / (op.replace(":", "_") + ".json")
        try:
            if tpath.exists():
                tables = json.loads(tpath.read_text(encoding="utf-8"))
            else:
                tables = http.get_json("%s/TABLAS_OPERACION/%s" % (BASE, op), timeout=120)
                tpath.write_text(json.dumps(tables, ensure_ascii=False), encoding="utf-8")
        except (http.FetchError, ValueError) as e:
            failed.append("%s\t%s" % (op, str(e)[:160]))
            continue
        files.append(str(tpath))
        for t in tables:
            if limit is not None and n_tables >= limit:
                break
            dest = out_dir / "data" / op.replace(":", "_") / ("%s.json" % t["Id"])
            if dest.exists() and limit is None:
                files.append(str(dest))
                n_tables += 1
                continue
            params = {"tip": "A"}
            if limit is not None:
                params["nult"] = SAMPLE_NULT
            try:
                text = http.get_text("%s/DATOS_TABLA/%s" % (BASE, t["Id"]), params=params, timeout=300)
                series = json.loads(text)
            except (http.FetchError, ValueError) as e:
                failed.append("%s/%s\t%s" % (op, t["Id"], str(e)[:160]))
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
            files.append(str(dest))
            n_tables += 1
            n_series += len(series)
            time.sleep(0.15)
    if failed:
        (out_dir / "data").mkdir(exist_ok=True)
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {
        "files": files,
        "records": n_series,
        "notes": "%d tables, %d series, %d failures (of %d operations)" % (n_tables, n_series, len(failed), len(codes)),
    }
