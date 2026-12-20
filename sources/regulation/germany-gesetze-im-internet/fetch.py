"""Fetch germany-gesetze-im-internet: all current German federal laws and ordinances as XML (gesetze-im-internet.de).

  https://www.gesetze-im-internet.de/gii-toc.xml              table of contents: <item><title/><link>.../{slug}/xml.zip</link></item>
  https://www.gesetze-im-internet.de/{slug}/xml.zip           the law as XML (one zip each, plus embedded images if any)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N laws in the table of contents
  limit=None -> every law (about 6,100; resumable: existing zips are skipped)
"""

import re
from pathlib import Path

from ofd import http

TOC = "https://www.gesetze-im-internet.de/gii-toc.xml"
ITEM = re.compile(r"<title>(.*?)</title>\s*<link>https?://www\.gesetze-im-internet\.de/([^/]+)/xml\.zip</link>", re.S)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    toc = http.get(TOC).content
    (out_dir / "gii-toc.xml").write_bytes(toc)
    items = ITEM.findall(toc.decode("utf-8", errors="replace"))
    if not items:
        raise RuntimeError("no items in gii-toc.xml: format changed")
    if limit is not None:
        items = items[:limit]
    files, nbytes = [], 0
    for title, slug in items:
        dest = out_dir / "zips" / (slug + ".zip")
        if not dest.exists():
            http.download("https://www.gesetze-im-internet.de/%s/xml.zip" % slug, dest)
        nbytes += dest.stat().st_size
        if len(files) < 20:
            files.append(str(dest))
    return {"files": files, "records": len(items), "notes": "%d laws, %.1f MB zipped" % (len(items), nbytes / 1e6)}
