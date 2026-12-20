"""Fetch wikipedia-dumps: English Wikipedia article dump (wikitext XML), from dumps.wikimedia.org.

Official dumps: https://dumps.wikimedia.org/enwiki/latest/ . The "pages-articles-multistream" dump is split into ~65
part files (enwiki-latest-pages-articles-multistream<N>.xml-p<first>p<last>.bz2), each a self-contained bz2 XML
(<mediawiki><page>...). Finance/economics subset: select pages after download by category / title list
(Category:Finance, Economics, Banking, Investment, Accounting, Financial markets, ... or the WikiProject Finance and
Economics article list); the dump itself has no server-side category filter.

fetch(out_dir, limit=None)
  limit=N  -> sample: first 3 MB of the first part file, decompressed (bz2 streaming; cut mid-page, last
              incomplete page dropped); limit caps pages kept (default all in the 3 MB, ~ a few hundred)
  limit=None -> every pages-articles-multistream part listed in the dump index for 'latest' (resumable, ~27 GB bz2)
"""

import bz2
import re
from pathlib import Path

from ofd import http

BASE = "https://dumps.wikimedia.org/enwiki/latest/"
PART = re.compile(r'href="(enwiki-latest-pages-articles-multistream\d+\.xml-p\d+p\d+\.bz2)"')


def _parts():
    return sorted(set(PART.findall(http.get_text(BASE, timeout=120))), key=lambda s: int(re.search(r"multistream(\d+)\.", s).group(1)))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    parts = _parts()
    if not parts:
        raise RuntimeError("no multistream part files found at " + BASE)
    if limit is not None:
        raw = http.get(BASE + parts[0], max_bytes=3_000_000).content
        chunks = []
        while raw:  # multistream file: many concatenated bz2 streams
            dec = bz2.BZ2Decompressor()
            try:
                chunks.append(dec.decompress(raw))
            except (OSError, EOFError):
                break
            raw = dec.unused_data if dec.eof else b""
        xml = b"".join(chunks).decode("utf-8", errors="replace")
        end = xml.rfind("</page>")
        xml = xml[: end + 7] + "\n</mediawiki>\n"
        n = xml.count("<page>")
        (out_dir / "sample-pages.xml").write_text(xml, encoding="utf-8")
        return {
            "files": [str(out_dir / "sample-pages.xml")],
            "records": n,
            "notes": "%d pages from first 3 MB of %s; %d parts exist" % (n, parts[0], len(parts)),
        }
    got = []
    for p in parts:
        dest = out_dir / p
        if not dest.exists():
            http.download(BASE + p, dest, timeout=600)
        got.append(str(dest))
    return {"files": got[:20], "records": len(got), "notes": "%d part files" % len(got)}
