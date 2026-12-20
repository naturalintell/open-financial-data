"""Fetch wikibooks-wikiversity-dumps: English Wikibooks and Wikiversity page dumps (wikitext XML, bz2).

Wikibooks holds open textbooks (including economics, accounting, finance and investing books) and Wikiversity holds
open course material. Both dumps are a single bz2 each (about 204 MB and 117 MB).
  https://dumps.wikimedia.org/enwikibooks/latest/enwikibooks-latest-pages-articles.xml.bz2
  https://dumps.wikimedia.org/enwikiversity/latest/enwikiversity-latest-pages-articles.xml.bz2

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N pages of each dump, from a ranged download of the first 600 KB of the bz2
                (decompressed with bz2.BZ2Decompressor), written as an XML fragment
  limit=None -> both full dump files, resumable (existing files are skipped)
"""

import bz2
import re
from pathlib import Path

from ofd import http

DUMPS = {
    "enwikibooks": "https://dumps.wikimedia.org/enwikibooks/latest/enwikibooks-latest-pages-articles.xml.bz2",
    "enwikiversity": "https://dumps.wikimedia.org/enwikiversity/latest/enwikiversity-latest-pages-articles.xml.bz2",
}


def sample(url, n_pages):
    raw = http.get(url, max_bytes=600_000).content
    text = bz2.BZ2Decompressor().decompress(raw).decode("utf-8", errors="replace")
    head = text[: text.find("<page>")]
    pages = re.findall(r"<page>.*?</page>", text, flags=re.S)[:n_pages]
    return head + "\n".join(pages) + "\n</mediawiki>\n", len(pages)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records = [], 0
    for name, url in DUMPS.items():
        if limit is None:
            dest = out_dir / (name + "-latest-pages-articles.xml.bz2")
            if not dest.exists():
                http.download(url, dest)
            files.append(str(dest))
        else:
            xml, n = sample(url, limit)
            dest = out_dir / (name + "-sample.xml")
            dest.write_text(xml, encoding="utf-8")
            files.append(str(dest))
            records += n
    return {"files": files, "records": records, "notes": "%s" % ("full dumps" if limit is None else "first %d pages of each dump" % limit)}
