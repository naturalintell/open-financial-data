"""Fetch ibge-sidra: IBGE SIDRA (Sistema IBGE de Recuperacao Automatica), Brazil's national statistics database, keyless.

Catalogue: https://servicodados.ibge.gov.br/api/v3/agregados lists ~70 surveys ("pesquisas") and ~9,400 tables ("agregados").
Per table: /agregados/{id}/metadados (variables, classifications, territorial levels) and /agregados/{id}/periodos.
Data: https://apisidra.ibge.gov.br/values/t/{id}/n{level}/all/v/all/p/{periods}/c{class}/all/f/n (max 100,000 values per call;
we split by period when the API says the request is too large).
Saved files:
  structure/agregados.json     survey -> tables catalogue
  meta/{id}.json               table metadata
  data/{id}.csv                one CSV per table (header: column labels as returned by SIDRA)
  data/_failed.txt             tables skipped or failed (no coarse territorial level, errors)

fetch(out_dir, limit=None)
  limit=N    -> sample: N priority tables (IPCA, INPC, GDP, unemployment, industry, retail ...), the latest 12 periods only
  limit=None -> every table at national / regional / state level (N1, else N2, else N3), all periods; resumable
"""

import csv
import io
import json
import re
import socket
from pathlib import Path

from ofd import http

_ga = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: [r for r in _ga(*a, **k) if r[0] == socket.AF_INET] or _ga(*a, **k)

V3 = "https://servicodados.ibge.gov.br/api/v3/agregados"
VALUES = "https://apisidra.ibge.gov.br/values"
PRIORITY = [1737, 7060, 1419, 1620, 6381, 5932, 8888, 8882, 3416, 7062, 1846, 6612]
SAMPLE_PERIODS = 12
LEVELS = ["N1", "N2", "N3"]


def _level(meta):
    levels = meta.get("nivelTerritorial") or {}
    avail = set(levels.get("Administrativo", []) + levels.get("Especial", []) + levels.get("IBGE", []))
    for lv in LEVELS:
        if lv in avail:
            return lv.lower()
    return None


def _values_url(tid, level, periods, classes):
    url = "%s/t/%s/%s/all/v/all/p/%s" % (VALUES, tid, level, ",".join(periods))
    for c in classes:
        url += "/c%s/all" % c
    return url + "/f/n"


def _rows(text):
    d = json.loads(text)
    if not isinstance(d, list) or len(d) < 2:
        return None, []
    header = [d[0].get(k, k) for k in d[0]]
    keys = list(d[0].keys())
    return header, [[r.get(k, "") for k in keys] for r in d[1:]]


def _pull(tid, level, periods, classes, writer_state):
    """Request periods; on 'too many values' split the period list in half."""
    try:
        text = http.get_text(_values_url(tid, level, periods, classes), timeout=300)
    except http.FetchError as e:
        bad = re.search(r"Par.metro C(\d+) ", str(e))
        if e.status == 400 and bad and int(bad.group(1)) in classes:  # classification listed in metadata but not valid here
            return _pull(tid, level, periods, [c for c in classes if c != int(bad.group(1))], writer_state)
        if e.status == 400 and "excedeu" in str(e) and len(periods) > 1:
            h = len(periods) // 2
            _pull(tid, level, periods[:h], classes, writer_state)
            _pull(tid, level, periods[h:], classes, writer_state)
            return
        raise
    header, rows = _rows(text)
    if not rows:
        return
    if writer_state["header"] is None:
        writer_state["header"] = header
        writer_state["w"].writerow(header)
    writer_state["w"].writerows(rows)
    writer_state["n"] += len(rows)


def fetch_table(tid, meta, out_dir, limit_periods=None):
    level = _level(meta)
    if level is None:
        raise ValueError("no N1/N2/N3 level")
    per = http.get_json("%s/%s/periodos" % (V3, tid), timeout=60)
    periods = [p["id"] for p in per]
    if limit_periods:
        periods = periods[-limit_periods:]
    classes = [c["id"] for c in (meta.get("classificacoes") or [])]
    buf = io.StringIO()
    st = {"header": None, "w": csv.writer(buf), "n": 0}
    _pull(tid, level, periods, classes, st)
    (out_dir / "data" / ("%s.csv" % tid)).write_text(buf.getvalue(), encoding="utf-8")
    return st["n"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    for sub in ("structure", "meta", "data"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    agg = http.get_json(V3, timeout=180)
    (out_dir / "structure" / "agregados.json").write_text(json.dumps(agg, ensure_ascii=False), encoding="utf-8")
    tids = [int(t["id"]) for s in agg for t in s["agregados"]]
    if not tids:
        raise RuntimeError("no tables in the IBGE catalogue (API changed?)")
    if limit is not None:
        pri = [t for t in PRIORITY if t in set(tids)]
        tids = (pri + [t for t in tids if t not in pri])[: limit * 2]
    files, failed, records, done = [str(out_dir / "structure" / "agregados.json")], [], 0, 0
    for tid in tids:
        if limit is not None and done >= limit:
            break
        data_file = out_dir / "data" / ("%s.csv" % tid)
        if data_file.exists():
            files.append(str(data_file))
            done += 1
            continue
        try:
            meta = http.get_json("%s/%s/metadados" % (V3, tid), timeout=60)
            (out_dir / "meta" / ("%s.json" % tid)).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            n = fetch_table(tid, meta, out_dir, SAMPLE_PERIODS if limit is not None else None)
        except (http.FetchError, ValueError, KeyError) as e:
            failed.append("%s\t%s" % (tid, str(e)[:160].replace("\n", " ")))
            continue
        records += n
        done += 1
        files.append(str(data_file))
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {
        "files": files,
        "records": records,
        "notes": "%d tables fetched, %d failed or skipped, %d values" % (done, len(failed), records),
    }
