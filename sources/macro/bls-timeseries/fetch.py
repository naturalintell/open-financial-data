"""Fetch bls-timeseries: BLS time-series flat files from https://download.bls.gov/pub/time.series/.

One directory per survey (ap, bd, ce, cu, eb, ec, en, jt, la, ln, oe, pc, pr, sm, ...), each holding
<id>.series, <id>.data.* (tab separated: series_id, year, period, value, footnote_codes) and lookup files
(<id>.period, <id>.area, <id>.industry, ...), plus <id>.txt documentation.

BLS answers 403 to clients without a contact address in the User-Agent, so ofd.http adds OFD_CONTACT from .env
(as for sec.gov); the address is sent only to download.bls.gov.
BLS's access policy asks for no more than ~20 requests a minute; this fetcher paces at about 15.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest data files of survey cu (CPI-U) plus its lookup files
  limit=None -> every file in every survey directory (except /compressed/ and the redundant <id>.data.0.Current files
                that duplicate <id>.data.1.AllData), resumable
"""

import re
import time
from pathlib import Path

from ofd import http

BASE = "https://download.bls.gov/pub/time.series/"
ENTRY = re.compile(r'(\d+|&lt;dir&gt;)\s*<A HREF="([^"]+)">', re.I)
PAUSE = 4.0


def listing(url):
    time.sleep(PAUSE)
    html = http.get_text(url)
    out = []
    for size, href in ENTRY.findall(html):
        if href.endswith("/") and "Parent" in href:
            continue
        out.append((href, None if size.lower().startswith("&lt;") else int(size)))
    return out


def fetch(out_dir, limit=None):
    http.user_agent(BASE)  # fail early with NeedsSetup if OFD_CONTACT is missing
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    surveys = (
        ["cu"]
        if limit is not None
        else [h.strip("/").split("/")[-1] for h, size in listing(BASE) if size is None and not h.rstrip("/").endswith("compressed")]
    )
    files, total = [], 0
    for s in surveys:
        entries = [(h, sz) for h, sz in listing(BASE + s + "/") if sz is not None]
        names = {h.rsplit("/", 1)[1] for h, _ in entries}
        if "%s.data.1.AllData" % s in names:  # data.0.Current is a strict subset of data.1.AllData
            entries = [e for e in entries if not e[0].endswith("%s.data.0.Current" % s)]
        if limit is not None:
            data = sorted([e for e in entries if ".data." in e[0]], key=lambda e: e[1] or 0)[:limit]
            entries = [e for e in entries if ".data." not in e[0] and (e[1] or 0) < 2_000_000] + data
        for href, size in entries:
            name = href.rstrip("/").split("/")[-1]
            dest = out_dir / s / name
            if not dest.exists():
                time.sleep(PAUSE)
                http.download("https://download.bls.gov" + href, dest)
            files.append(str(dest))
            total += dest.stat().st_size
    return {"files": files[:40], "records": len(files), "notes": "%d files, %.1f MB" % (len(files), total / 1e6)}
