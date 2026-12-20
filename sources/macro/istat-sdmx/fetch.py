"""Fetch istat-sdmx: ISTAT (Italian National Institute of Statistics) IstatData, the SDMX 2.1 REST service behind esploradati.istat.it, keyless.

The dataflow catalogue lists ~5,080 dataflows; ~1,120 are base dataflows (the rest, with _DF_ in the id, are pre-cut views of a base flow and
are skipped to avoid duplicates). Topics: national accounts, consumer prices, labour force, industry, trade, population, agriculture, regional data.
Saved files:
  structure/dataflows.xml        catalogue (ids, English and Italian names, last update)
  data/{flow}.csv                SDMX-CSV 1.0 with codes (and, for big flows, ten-year windows concatenated)
  data/_failed.txt               dataflows that errored

ISTAT asks clients to stay at about 5 requests per minute (heavier use gets the IP blocked), so this fetcher waits 13 s between data calls.

fetch(out_dir, limit=None)
  limit=N    -> sample: N priority dataflows (prices, GDP, labour, industry, trade), observations since mid last year
  limit=None -> every base dataflow in full (about 1,100 requests = 4+ hours at the polite pace); resumable by file
"""

import re
import socket
import time
from pathlib import Path

from ofd import http

_ga = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: [r for r in _ga(*a, **k) if r[0] == socket.AF_INET] or _ga(*a, **k)

BASE = "https://esploradati.istat.it/SDMXWS/rest"
CSV = {"Accept": "application/vnd.sdmx.data+csv;version=1.0.0"}
PAUSE = 13.0
WANT = re.compile(
    r"consumer price|gross domestic|national accounts|labour force|unemploy|industrial production|foreign trade|balance of payments|business confidence|government debt|retail",
    re.I,
)


def flows(xml):
    out = []
    for blk in xml.split("<structure:Dataflow ")[1:]:
        m = re.match(r'id="([^"]+)"', blk)
        if not m or "_DF_" in m.group(1):
            continue
        ver = re.search(r'version="([^"]+)"', blk[:300])
        name = re.search(r'<common:Name xml:lang="en">([^<]*)', blk)
        out.append((m.group(1), ver.group(1) if ver else "1.0", name.group(1) if name else ""))
    return out


def get_flow(fid, ver, dest, sample):
    url = "%s/data/IT1,%s,%s/ALL/" % (BASE, fid, ver)
    # lastNObservations makes the ISTAT server stall on large flows; a startPeriod filter answers (slowly: ~90 s for 1.4 MB)
    params = {"startPeriod": str(time.gmtime().tm_year - 1) + "-06"} if sample else None
    try:
        r = http.get(url, params=params, headers=CSV, timeout=600)
        dest.write_bytes(r.content)
        return
    except http.FetchError as e:
        if sample or e.status in (404, 401, 403):
            raise
    # too large for one response: ten-year windows
    first = True
    tmp = dest.with_name(dest.name + ".part")
    with open(tmp, "wb") as fh:
        for y in range(1950, time.gmtime().tm_year + 1, 10):
            time.sleep(PAUSE)
            try:
                r = http.get(url, params={"startPeriod": str(y), "endPeriod": str(y + 9)}, headers=CSV, timeout=600)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            body = r.content
            if not first and b"\n" in body:
                body = body.split(b"\n", 1)[1]
            fh.write(body)
            first = False
    tmp.replace(dest)  # a half-written file must not look finished to the resume check


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "structure").mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(exist_ok=True)
    xml = http.get_text(BASE + "/dataflow/IT1", timeout=600)
    (out_dir / "structure" / "dataflows.xml").write_text(xml, encoding="utf-8")
    fl = flows(xml)
    if not fl:
        raise RuntimeError("no dataflows parsed (format changed?)")
    if limit is not None:
        fl = sorted(fl, key=lambda f: 0 if WANT.search(f[2]) else 1)[:limit]
    files, failed, rows = [str(out_dir / "structure" / "dataflows.xml")], [], 0
    for fid, ver, name in fl:
        dest = out_dir / "data" / (fid + ".csv")
        if dest.exists() and limit is None:
            files.append(str(dest))
            continue
        if rows or failed or len(files) > 1:
            time.sleep(PAUSE)
        try:
            get_flow(fid, ver, dest, limit is not None)
        except http.FetchError as e:
            failed.append("%s\t%s" % (fid, str(e)[:160].replace("\n", " ")))
            continue
        files.append(str(dest))
        rows += max(0, dest.read_bytes().count(b"\n") - 1)
    if failed:
        (out_dir / "data" / "_failed.txt").write_text("\n".join(failed) + "\n", encoding="utf-8")
    return {"files": files, "records": rows, "notes": "%d of %d base dataflows ok, %d rows" % (len(fl) - len(failed), len(fl), rows)}
