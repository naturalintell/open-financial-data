"""Fetch congress-gov-bills: bill text (BILLS) and bill status/actions (BILLSTATUS) from GovInfo bulk data.

  BILLS      https://www.govinfo.gov/bulkdata/BILLS/{congress}/{session}/{type}/BILLS-{congress}-{session}-{type}.zip
             every version of every bill as USLM XML (113th Congress, 2013, to present)
  BILLSTATUS https://www.govinfo.gov/bulkdata/BILLSTATUS/{congress}/{type}/BILLSTATUS-{congress}-{type}.zip
             one XML per bill: sponsors, cosponsors, committees, actions, CBO estimates, subjects (108th, 2003, to present)
  type in hr, s, hjres, sjres, hres, sres, hconres, sconres

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N zips, newest congress first, smallest bill types first
  limit=None -> every zip for every congress (resumable: existing zips are skipped; 404s are skipped)
"""

from pathlib import Path

from ofd import http

ROOT = "https://www.govinfo.gov/bulkdata"
LIST = ROOT + "/json/%s"
HDR = {"Accept": "application/json"}
TYPES = ["sconres", "hconres", "sjres", "hjres", "sres", "hres", "s", "hr"]  # roughly smallest first


def _congresses(collection):
    files = http.get_json(LIST % collection, headers=HDR)["files"]
    return sorted((f["name"] for f in files if f.get("folder") and f["name"].isdigit()), key=int, reverse=True)


def _units():
    """Yield (relative path, url) for every candidate zip, newest congress first."""
    text_congresses = set(_congresses("BILLS"))
    for c in _congresses("BILLSTATUS"):
        for t in TYPES:
            yield ("BILLSTATUS/%s/BILLSTATUS-%s-%s.zip" % (c, c, t), "%s/BILLSTATUS/%s/%s/BILLSTATUS-%s-%s.zip" % (ROOT, c, t, c, t))
            if c in text_congresses:
                for s in ("1", "2"):
                    name = "BILLS-%s-%s-%s.zip" % (c, s, t)
                    yield ("BILLS/%s/%s/%s" % (c, s, name), "%s/BILLS/%s/%s/%s/%s" % (ROOT, c, s, t, name))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, done, nbytes = [], 0, 0
    for rel, url in _units():
        if limit is not None and done >= limit:
            break
        dest = out_dir / rel
        if not dest.exists():
            try:
                http.download(url, dest)
            except http.FetchError as e:
                if e.status == 404:  # e.g. no concurrent resolutions in that session
                    continue
                raise
        files.append(str(dest))
        nbytes += dest.stat().st_size
        done += 1
    return {"files": files[:20], "records": done, "notes": "%d zips, %.1f MB compressed" % (done, nbytes / 1e6)}
