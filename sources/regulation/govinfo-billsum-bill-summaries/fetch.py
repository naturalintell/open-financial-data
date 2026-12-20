"""Fetch govinfo-billsum-bill-summaries: CRS bill summaries from the GovInfo bulk data repository.

One XML file per measure:  /bulkdata/BILLSUM/{congress}/{type}/BILLSUM-{congress}{type}{number}.xml
Congresses are discovered from the repository root, bill types from each congress page.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N files of the newest congress, spread over all bill types
  limit=None -> every file of every congress (113th onward); resumable (existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

ROOT = "https://www.govinfo.gov/bulkdata/BILLSUM"


def _names(html, pattern):
    seen = []
    for m in re.findall(pattern, html):
        if m not in seen:
            seen.append(m)
    return seen


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    congresses = _names(http.get_text(ROOT), r'data-name="(\d+)(?:st|nd|rd|th) Congress')
    if not congresses:
        raise RuntimeError("no congresses found at %s" % ROOT)
    files, count = [], 0
    for c in congresses:
        types = _names(http.get_text("%s/%s" % (ROOT, c)), r'data-name="([a-z]+)"')
        for t in types:
            listing = http.get_text("%s/%s/%s" % (ROOT, c, t))
            names = _names(listing, r'data-name="(BILLSUM-[^"]+\.xml)"')
            if limit:
                names = names[: max(1, limit // len(types))]  # spread the sample over all bill types
            for name in names:
                dest = out_dir / c / t / name
                if not dest.exists():
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    http.download("%s/%s/%s/%s" % (ROOT, c, t, name), dest, retries=2)
                files.append(str(dest))
                count += 1
                if limit and count >= limit + len(types):
                    return {"files": files[:20], "records": count, "notes": "sample of %d measure summary files" % count}
        if limit:
            break
    return {"files": files[:20], "records": count, "notes": "%d measure summary files" % count}
