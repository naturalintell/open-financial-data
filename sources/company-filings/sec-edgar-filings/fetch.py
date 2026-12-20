"""Fetch sec-edgar-filings: the EDGAR archive itself, indexes plus the daily feed tarballs.

Layers (all under https://www.sec.gov/Archives/edgar/):
  full-index/{yyyy}/QTR{q}/{form,company,master}.idx|.gz|.json   every filing since 1993 Q1 (rebuilt weekly)
  daily-index/{yyyy}/QTR{q}/...                                 per-day indexes
  Feed/{yyyy}/QTR{q}/{yyyymmdd}.nc.tar.gz                       one tarball per filing day holding every public
                                                                filing of that day as <accession>.nc (SGML)
  Oldloads/{yyyy}/QTR{q}/{yyyymmdd}.nc.tar.gz                   older daily concatenations
  data/{cik}/{accession-nodash}/                                per-filing folder (index.json, documents, XBRL)
The per-form-type text slices (10-K, 10-Q, 8-K, proxies, prospectuses, 6-K/20-F, comment letters) have their own
source ids; this source is the master index plus the raw feed for everything.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: master.idx of the newest available quarter, cut at 2 MB, plus the first 3 MB of the
                newest N feed tarballs' (N capped at 2) gzip stream and the folder listing json
  limit=None -> all quarterly master.idx and form.idx files, then every Feed tarball (resumable). Multi-TB.

Needs OFD_CONTACT in .env. Keep to 10 requests/second.
"""

import json
from pathlib import Path

from ofd import http
from ofd.kit import edgar

ROOT = "https://www.sec.gov/Archives/edgar/"
FIRST = (1993, 1)


def _listing(path):
    """Directory listing as JSON: {'directory': {'item': [{'name', 'size', ...}]}}"""
    return http.get_json(ROOT + path + "index.json")["directory"]["item"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    sample = limit is not None
    for y, q in edgar.quarters_newest_first(FIRST):
        base = "%d/QTR%d/" % (y, q)
        try:
            for name in ("master.idx", "form.idx"):
                dest = out_dir / "full-index" / ("%d_QTR%d_%s" % (y, q, name))
                if not dest.exists():
                    http.download(ROOT + "full-index/" + base + name, dest, max_bytes=2_000_000 if sample else None, resume=not sample)
                files.append(str(dest))
                records += dest.read_text(encoding="latin-1").count("\n")
                if sample:
                    break
            items = [i for i in _listing("Feed/" + base) if i["name"].endswith(".nc.tar.gz")]
        except http.FetchError as e:
            if e.status in (403, 404):
                if sample:
                    continue
                continue
            raise
        (out_dir / "feed-listing").mkdir(exist_ok=True)
        lst = out_dir / "feed-listing" / ("%d_QTR%d.json" % (y, q))
        lst.write_text(json.dumps(items), encoding="utf-8")
        files.append(str(lst))
        todo = sorted(items, key=lambda i: i["name"], reverse=True)
        if sample:
            todo = todo[: min(limit, 2)]
        for it in todo:
            dest = out_dir / "feed" / str(y) / ("QTR%d" % q) / it["name"]
            if not dest.exists():
                http.download(ROOT + "Feed/" + base + it["name"], dest, max_bytes=3_000_000 if sample else None, resume=not sample)
            files.append(str(dest))
        if sample:
            break
    return {
        "files": files[:20],
        "records": records,
        "notes": "index lines counted; feed tarballs cut at 3 MB in sample mode (a truncated gzip is still readable)",
    }
