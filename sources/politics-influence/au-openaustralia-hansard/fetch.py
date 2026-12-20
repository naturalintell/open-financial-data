"""Fetch au-openaustralia-hansard: Australian federal Hansard (House of Representatives and Senate) as XML, one file per sitting day.

The OpenAustralia Foundation publishes the parsed Hansard it scrapes from ParlInfo as a static Apache file tree:
  https://data.openaustralia.org.au/scrapedxml/representatives_debates/YYYY-MM-DD.xml
  https://data.openaustralia.org.au/scrapedxml/senate_debates/YYYY-MM-DD.xml
Each file has <major-heading>, <minor-heading> (bill or topic title), <speech> elements with speaker id and name, and
<division> records. Coverage in the tree starts February 2006 and is updated daily.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N sitting-day files spread evenly across both chambers and all years
  limit=None -> every file in both chambers (about 2,300 files, ~1.8 GB); resumable, existing files are skipped
"""

import re
from pathlib import Path

from ofd import http

ROOT = "https://data.openaustralia.org.au/scrapedxml/"
CHAMBERS = ["representatives_debates", "senate_debates"]


def _list(chamber):
    html = http.get_text(ROOT + chamber + "/")
    return sorted(set(re.findall(r'href="(\d{4}-\d\d-\d\d[a-z]?\.xml)"', html)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    plan = []
    for ch in CHAMBERS:
        names = _list(ch)
        if limit is not None:
            k = max(1, limit // len(CHAMBERS))
            step = max(1, len(names) // k)
            names = names[::step][:k]
        plan += [(ch, n) for n in names]
    files, nbytes = [], 0
    for ch, name in plan:
        dest = out_dir / ch / name
        if dest.exists() and dest.stat().st_size > 0:
            files.append(str(dest))
            continue
        r = http.download(ROOT + ch + "/" + name, dest)
        nbytes += r["bytes"]
        files.append(str(dest))
    return {"files": files[:20], "records": len(plan), "notes": "%d sitting-day XML files, %.1f MB downloaded" % (len(plan), nbytes / 1e6)}
