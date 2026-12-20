"""Fetch cme-group-market-data: the public, keyless part of CME Group's data, served from ftp.cmegroup.com.

CME's paid products (DataMine tick history, Market Data API, real-time and settlement feeds) are licensed,
and cmegroup.com blocks scrapers. CME also runs an anonymous FTP site (ftp://ftp.cmegroup.com/pub/) that
publishes regulatory and reference files for anyone. This fetcher takes three groups from it, newest first:

  sdr     /pub/sdr/{commodities|credit|equity|fx|rates}/{YYYY}/{MM}/RT.*.zip
          CME Swap Data Repository public price dissemination (CFTC Part 43 real-time public reporting):
          one zip of CSV per day per asset class, one row per disseminated swap event (price, notional,
          tenor, underlier). Commodities from 2008, FX from 2009, rates from 2009, credit from 2014,
          equity from 2020.
  volume  /pub/daily_volume/daily_volume_YYYYMMDD.xlsx   daily exchange volume and open interest workbooks
          (2014-present) plus the yearly bundle daily_volume_reports_2013.zip
  tcf     /pub/settle/TCF/TCF_YYYYMMDD.csv   Treasury futures invoice conversion factors by CUSIP
          (the .xlsx twins are skipped)

Not fetched: /pub/fprf (product reference, 77 GB of near-duplicate daily dumps), /pub/webmthly (monthly PDF
volume reports), /pub/span (margin parameters), /pub/delivery_reports, /pub/irs (rate quotes).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest files of every group (and of every SDR asset class)
  limit=None -> every file of the three groups (about 12,000 SDR zips ~0.66 GB zipped, 3,300 workbooks,
                about 750 conversion-factor CSVs); resumable, a file is skipped if it exists with the same size
"""

import ftplib
import re
import time
from pathlib import Path


HOST = "ftp.cmegroup.com"
SDR_CLASSES = ["commodities", "credit", "equity", "fx", "rates"]
DELAY = 0.2  # seconds between transfers: be polite to a shared public FTP


class _Conn:
    """One anonymous FTP connection that reconnects after a timeout or drop."""

    def __init__(self):
        self.ftp = None

    def _open(self):
        self.close()
        self.ftp = ftplib.FTP(HOST, timeout=120)
        self.ftp.login()  # anonymous

    def close(self):
        if self.ftp is not None:
            try:
                self.ftp.close()
            except Exception:
                pass
            self.ftp = None

    def call(self, fn):
        last = None
        for attempt in range(4):
            try:
                if self.ftp is None:
                    self._open()
                return fn(self.ftp)
            except (ftplib.error_temp, EOFError, OSError) as e:
                last = e
                self.close()
                time.sleep(2 * (attempt + 1))
        raise RuntimeError("FTP failed after retries: %s" % last)

    def listdir(self, path):
        """[(is_dir, size, name)] from a LIST of `path`."""

        def run(ftp):
            lines = []
            ftp.retrlines("LIST " + path, lines.append)
            return lines

        out = []
        for line in self.call(run):
            parts = line.split(None, 8)
            if len(parts) == 9 and parts[0][0] in "d-":
                out.append((parts[0][0] == "d", int(parts[4]), parts[8]))
        return out

    def download(self, path, dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")

        def run(ftp):
            with open(tmp, "wb") as fh:
                ftp.retrbinary("RETR " + path, fh.write)

        self.call(run)
        tmp.replace(dest)


def _newest_first(names):
    return sorted(names, reverse=True)


def _sdr(conn, cls):
    """Yield (remote path, size, relative local path) for one asset class, newest first."""
    base = "/pub/sdr/" + cls
    years = _newest_first(n for d, _, n in conn.listdir(base) if d and n.isdigit())
    for y in years:
        months = _newest_first(n for d, _, n in conn.listdir("%s/%s" % (base, y)) if d and n.isdigit())
        for m in months:
            files = [(s, n) for d, s, n in conn.listdir("%s/%s/%s" % (base, y, m)) if not d and n.endswith(".zip")]
            for s, n in sorted(files, key=lambda t: t[1], reverse=True):
                yield "%s/%s/%s/%s" % (base, y, m, n), s, "sdr/%s/%s/%s/%s" % (cls, y, m, n)


def _flat(conn, folder, pattern, subdir):
    rx = re.compile(pattern)
    files = [(s, n) for d, s, n in conn.listdir(folder) if not d and rx.fullmatch(n)]
    for s, n in sorted(files, key=lambda t: ("reports" not in t[1], t[1]), reverse=True):  # yearly bundles last
        yield "%s/%s" % (folder, n), s, "%s/%s" % (subdir, n)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    conn = _Conn()
    groups = [(cls, _sdr(conn, cls)) for cls in SDR_CLASSES]
    groups.append(("volume", _flat(conn, "/pub/daily_volume", r"daily_volume_(\d{8}\.xlsx|reports_\d{4}\.zip)", "daily_volume")))
    groups.append(("tcf", _flat(conn, "/pub/settle/TCF", r"TCF_\d{8}\.csv", "tcf")))
    files, nbytes, fetched, skipped = [], 0, 0, 0
    per_group = {}
    for name, it in groups:
        got = 0
        for remote, size, rel in it:
            if limit is not None and got >= limit:
                break
            dest = out_dir / rel
            if dest.exists() and dest.stat().st_size == size:
                skipped += 1
            else:
                conn.download(remote, dest)
                fetched += 1
                time.sleep(DELAY)
            files.append(str(dest))
            nbytes += dest.stat().st_size
            got += 1
        per_group[name] = got
    conn.close()
    if not files:
        raise RuntimeError("no files found on ftp://%s/pub (layout changed?)" % HOST)
    return {
        "files": files[:60],
        "records": len(files),
        "notes": "%d files (%d new, %d already present), %d bytes; per group %s" % (len(files), fetched, skipped, nbytes, per_group),
    }
