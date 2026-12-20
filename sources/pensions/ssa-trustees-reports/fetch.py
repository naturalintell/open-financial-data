"""Fetch ssa-trustees-reports: Social Security (OASDI) Trustees Reports, via the Internet Archive.

ssa.gov answers 403 to every honest, non-browser client, and spoofing a browser is not allowed. The Internet
Archive's Wayback Machine holds copies of the report PDFs and serves them keyless, so each report is read from
  https://web.archive.org/web/2999id_/<original ssa.gov URL>      (id_ = raw original bytes; the timestamp
                                                                   redirects to the newest capture)
Original URL patterns on ssa.gov: /oact/TR/{YYYY}/tr{YYYY}.pdf (2010 onwards, also 2001+ in some years) and
/oact/TR/TR{yy}/tr{yy}.pdf (1997-2008). Each year tries both patterns; missing years are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest reports
  limit=None -> every report year 1997..current (resumable: existing PDFs skipped)
"""

import datetime as dt
import gzip
import time
from pathlib import Path

from ofd import http

WAYBACK = "https://web.archive.org/web/2999id_/"
FIRST_YEAR = 1997


def _candidates(y):
    yy = "%02d" % (y % 100)
    return ["https://www.ssa.gov/oact/TR/%d/tr%d.pdf" % (y, y), "https://www.ssa.gov/oact/TR/TR%s/tr%s.pdf" % (yy, yy)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, missing, failed = [], [], []
    for y in range(dt.date.today().year, FIRST_YEAR - 1, -1):
        if limit is not None and len(files) >= limit:
            break
        dest = out_dir / ("tr%d.pdf" % y)
        if dest.exists():
            files.append(str(dest))
            continue
        ok = False
        for url in _candidates(y):
            for attempt in range(4):  # the Wayback Machine drops requests under load: back off and retry
                try:
                    http.download(WAYBACK + url, dest, timeout=300)
                    break
                except http.FetchError as e:
                    if e.status in (403, 404) and attempt >= 1:
                        break  # no capture under this URL pattern (the first 404 is retried: Wayback 404s are sometimes transient)
                    if e.status not in (403, 404) and attempt == 3:
                        failed.append(y)
                    else:
                        time.sleep(3 * (attempt + 1))
                except OSError:
                    if attempt == 3:
                        failed.append(y)
                    else:
                        time.sleep(5 * (attempt + 1))
            if not dest.exists():
                continue
            raw = dest.read_bytes()
            if raw[:2] == b"\x1f\x8b":  # the Wayback Machine sometimes serves the PDF gzip-wrapped
                raw = gzip.decompress(raw)
                dest.write_bytes(raw)
            if raw[:5] == b"%PDF-":
                ok = True
                break
            dest.unlink()
        if ok:
            files.append(str(dest))
        else:
            missing.append(y)
    return {
        "files": files[:20],
        "records": len(files),
        "notes": "%d reports; no archived PDF for %s; failed after retries: %s (rerun to resume)"
        % (len(files), missing, sorted(set(failed))),
    }
