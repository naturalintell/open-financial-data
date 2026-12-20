"""Fetch govinfo-statutes-public-laws: US Statutes at Large (1789-present) and slip public laws as XML.

  STATUTE  https://www.govinfo.gov/bulkdata/STATUTE/{volume}/STATUTE-{volume}.xml     (volumes 1-138)
  PLAW     https://www.govinfo.gov/bulkdata/PLAW/{congress}/{public|private}/PLAW-{congress}{public|private}.zip

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N files, alternating the newest PLAW zips and the OLDEST (smallest) Statutes volumes
  limit=None -> every PLAW zip and every Statutes at Large volume (resumable: existing files are skipped)
"""

import itertools
from pathlib import Path

from ofd import http

LIST = "https://www.govinfo.gov/bulkdata/json/%s"
ROOT = "https://www.govinfo.gov/bulkdata"
HDR = {"Accept": "application/json"}


def _ls(path):
    return http.get_json(LIST % path, headers=HDR)["files"]


def _plaw():
    out = []
    for c in sorted((f["name"] for f in _ls("PLAW") if f["name"].isdigit()), key=int, reverse=True):
        for kind in ("public", "private"):
            name = "PLAW-%s-%s.zip" % (c, kind)
            out.append(("PLAW/%s/%s" % (c, name), "%s/PLAW/%s/%s/%s" % (ROOT, c, kind, name)))
    return out


def _statutes():
    vols = sorted((f["name"] for f in _ls("STATUTE") if f["name"].isdigit()), key=int)
    return [("STATUTE/STATUTE-%s.xml" % v, "%s/STATUTE/%s/STATUTE-%s.xml" % (ROOT, v, v)) for v in vols]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    plaw, stat = _plaw(), _statutes()
    units = [u for pair in itertools.zip_longest(plaw, stat) for u in pair if u]
    files, done, nbytes = [], 0, 0
    for rel, url in units:
        if limit is not None and done >= limit:
            break
        dest = out_dir / rel
        if not dest.exists():
            try:
                http.download(url, dest)
            except http.FetchError as e:
                if e.status == 404:  # congresses with no private laws
                    continue
                raise
        files.append(str(dest))
        nbytes += dest.stat().st_size
        done += 1
    return {"files": files[:20], "records": done, "notes": "%d files, %.1f MB" % (done, nbytes / 1e6)}
