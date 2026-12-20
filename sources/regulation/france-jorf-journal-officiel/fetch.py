"""Fetch france-jorf-journal-officiel: the Journal officiel de la Republique francaise (JORF), "Lois et Decrets", DILA open data.

DILA publishes https://echanges.dila.gouv.fr/OPENDATA/JORF/ with one full archive "Freemium_jorf_global_<stamp>.tar.gz"
(about 1.6 GB compressed) and a stream of incremental JORF_<stamp>.tar.gz files (one or more a day, 0.1 to 9 MB). The tar
holds XML: JORFCONT (issue table of contents), JORFTEXT (text with metadata, nature, NOR, ministry), JORFARTI (article
bodies) and JORFSCTA (sections). Laws, ordinances, decrees, arretes, decisions of the independent authorities (AMF, ACPR,
Autorite de la concurrence), appointments and notices since 1947 (older items partly).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: download the newest incremental archives (a few MB each) until N XML members are extracted
  limit=None -> download the full Freemium archive plus every incremental published after it into out_dir (resumable via
                .part files). Extraction is left to the collection run: `tar xzf` the archive, then apply the
                increments in date order.
"""

import re
import tarfile
from io import BytesIO
from pathlib import Path

from ofd import http

BASE = "https://echanges.dila.gouv.fr/OPENDATA/JORF/"


def _listing():
    html = http.get_text(BASE)
    full = sorted(set(re.findall(r'href="(Freemium_jorf_global_[0-9\-]+\.tar\.gz)"', html)))
    incr = sorted(set(re.findall(r'href="(JORF_[0-9\-]+\.tar\.gz)"', html)))
    if not full:
        raise RuntimeError("no Freemium_jorf_global archive found at %s" % BASE)
    return full[-1], incr


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    full, incr = _listing()
    if limit:
        files, n = [], 0
        for name in reversed(incr):
            raw = http.get(BASE + name, max_bytes=12_000_000).content
            if len(raw) >= 12_000_000:
                continue  # skip an unusually large increment in sample mode
            tf = tarfile.open(fileobj=BytesIO(raw), mode="r:gz")
            for m in tf:
                if not m.isfile() or not m.name.endswith(".xml"):
                    continue
                dest = out_dir / m.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(tf.extractfile(m).read())
                if len(files) < 20:
                    files.append(str(dest))
                n += 1
                if n >= limit:
                    break
            if n >= limit:
                break
        return {"files": files, "records": n, "notes": "sample from the newest JORF increments: %d XML members" % n}
    files = []
    stamp = re.search(r"global_([0-9]{8}-[0-9]{6})", full).group(1)
    for name in [full] + [i for i in incr if re.search(r"JORF_([0-9]{8}-[0-9]{6})", i).group(1) > stamp]:
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + name, dest, timeout=300)
        files.append(str(dest))
    return {"files": files[:20], "records": len(files), "notes": "archive + %d increments (not extracted)" % (len(files) - 1)}
