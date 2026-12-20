"""Fetch insee-bdm: INSEE Banque de Donnees Macro-economiques (BDM), France's macro time-series bank, via its keyless SDMX 2.1 REST API.

~244 dataflows and ~187,000 distinct series (CPI/IPC, national accounts CNA, labour/unemployment, business climate, industrial production,
producer prices, balance of payments, construction, trade, wages). SERIES_BDM is the all-series superset flow and is skipped here.
Saved files:
  structure/dataflows.xml           dataflow catalogue (names fr/en, number of series)
  data/{flow}/{n}.xml               SDMX structure-specific data messages; big flows are split on the sub-queries the API itself proposes
  data/_failed.txt                  flows or chunks that errored

fetch(out_dir, limit=None)
  limit=N    -> sample: N priority flows (IPC, CHOMAGE, CNA PIB, CLIMAT-AFFAIRES ...), last 2 observations per series
  limit=None -> every dataflow in full, resumable by flow directory
"""

import re
import socket
import time
from pathlib import Path

from ofd import http

_ga = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: [r for r in _ga(*a, **k) if r[0] == socket.AF_INET] or _ga(*a, **k)

BASE = "https://bdm.insee.fr/series/sdmx"
PRIORITY = [
    "CHOMAGE-TRIM-NATIONAL",
    "CNA-2014-PIB",
    "CLIMAT-AFFAIRES",
    "BALANCE-PAIEMENTS",
    "IPC-2015",
    "IPC-2025",
    "IPPI-2015",
    "IPI-2015",
]


def _get(path, params):
    """Return (status, body) without raising on HTTP errors, so a 413 body can be read for its suggested sub-queries."""
    url = http.with_params("%s/data/%s" % (BASE, path), params)
    try:
        r = http.request(url, timeout=300, retries=3)
        return r.status, r.text
    except http.FetchError as e:
        if e.status == 413:
            import urllib.request
            import urllib.error

            http.throttle(url)
            try:
                urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": http.user_agent(url)}), timeout=120)
            except urllib.error.HTTPError as he:
                return he.code, he.read().decode("utf-8", errors="replace")
        return e.status or 0, str(e)


def pull(path, out_dir, counter, params, failed, depth=0):
    """GET /data/<path>; on 413 recurse into the sub-queries the API lists in its error message."""
    status, body = _get(path, params)
    if status == 200:
        counter[0] += 1
        (out_dir / ("%05d.xml" % counter[0])).write_text(body, encoding="utf-8")
        return
    subs = [s.replace("/data/", "", 1) for s in re.findall(r"(/data/[^<\s]+)", body)] if status == 413 and depth < 6 else []
    if not subs:
        failed.append("%s\tHTTP %s %s" % (path, status, body[:120].replace("\n", " ")))
        return
    for s in subs:
        pull(s, out_dir, counter, params, failed, depth + 1)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "structure").mkdir(parents=True, exist_ok=True)
    xml = http.get_text(BASE + "/dataflow", timeout=180)
    (out_dir / "structure" / "dataflows.xml").write_text(xml, encoding="utf-8")
    flows = re.findall(r'<str:Dataflow id="([^"]+)"', xml)
    flows = [f for f in flows if f != "SERIES_BDM"]
    if not flows:
        raise RuntimeError("no dataflows parsed (format changed?)")
    flows.sort(key=lambda f: (PRIORITY.index(f) if f in PRIORITY else 99, f))
    if limit is not None:
        flows = flows[:limit]
    files, failed, n_chunks = [str(out_dir / "structure" / "dataflows.xml")], [], 0
    for f in flows:
        d = out_dir / "data" / f
        if d.exists() and limit is None and any(d.glob("*.xml")):
            files.extend(str(p) for p in sorted(d.glob("*.xml")))
            continue
        d.mkdir(parents=True, exist_ok=True)
        counter = [0]
        pull(f, d, counter, {"lastNObservations": 2} if limit is not None else None, failed)
        n_chunks += counter[0]
        files.extend(str(p) for p in sorted(d.glob("*.xml")))
        time.sleep(0.2)
    if failed:
        (out_dir / "data").mkdir(exist_ok=True)
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {"files": files, "records": n_chunks, "notes": "%d dataflows, %d data chunks, %d failures" % (len(flows), n_chunks, len(failed))}
