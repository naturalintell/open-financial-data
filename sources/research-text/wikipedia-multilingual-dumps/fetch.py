"""Fetch wikipedia-multilingual-dumps: non-English Wikipedia editions (wikitext XML dumps).

https://dumps.wikimedia.org/<lang>wiki/latest/<lang>wiki-latest-pages-articles.xml.bz2   keyless, official.
English is held by wikipedia-dumps; this source covers the other major editions. Finance and economics articles
are a few percent of each edition and can be cut by category (Category:Finance, Economics, Banking ... per language).

fetch(out_dir, limit=None)
  limit=N    -> first ~3 MB (compressed) of each of N language dumps (default 3: de, fr, ja), decompressed
                progressively; also records the full dump size of each (HEAD).
  limit=None -> the complete dump for every language in LANGS, resumable, kept as .bz2.
"""

import bz2
from pathlib import Path

from ofd import http

LANGS = [
    "de",
    "fr",
    "ja",
    "es",
    "ru",
    "pt",
    "it",
    "zh",
    "ar",
    "pl",
    "nl",
    "tr",
    "ko",
    "sv",
    "id",
    "vi",
    "uk",
    "fa",
    "cs",
    "hu",
    "he",
    "ro",
    "fi",
    "no",
    "da",
    "el",
    "th",
    "bg",
    "ca",
    "hi",
    "sr",
    "hr",
    "sk",
    "lt",
    "sl",
    "et",
    "bn",
    "ms",
]
BASE = "https://dumps.wikimedia.org/%swiki/latest/%swiki-latest-pages-articles.xml.bz2"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, sizes, pages = [], {}, 0
    if limit is not None:
        for lang in LANGS[: max(1, min(limit, 3))]:
            url = BASE % (lang, lang)
            sizes[lang] = http.content_length(url)
            raw = http.get(url, max_bytes=3_000_000).content
            text = bz2.BZ2Decompressor().decompress(raw)
            dest = out_dir / ("%swiki-first-3MB.xml" % lang)
            dest.write_bytes(text)
            pages += text.count(b"<page>")
            files.append(str(dest))
        return {"files": files, "records": pages, "notes": "decompressed prefixes; full compressed dump sizes in bytes: %s" % sizes}
    for lang in LANGS:
        dest = out_dir / ("%swiki-latest-pages-articles.xml.bz2" % lang)
        if dest.exists():
            continue
        http.download(BASE % (lang, lang), dest, timeout=900)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d language dumps" % len(files)}
