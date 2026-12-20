"""OPUS parallel-corpus downloads (monolingual sentence files, one gzip per language).

The OPUS static file tree (``object.pouta.csc.fi``, no key) holds one
``<lang>.txt.gz`` per language for each corpus, one sentence per line.
``fetch_mono`` downloads them (full run) or decodes the head of a few of them
(sample mode).

Pure function: ``decode_head``. Network: ``fetch_mono`` (through ``ofd.http``).
"""

from __future__ import annotations

import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ofd import http

SAMPLE_LANGS = ("en", "de", "fr")
SAMPLE_BYTES = 1_500_000


def decode_head(gz_head: bytes) -> List[str]:
    """Complete lines of a gzip file cut anywhere (a partial gzip decodes up to the cut)."""
    raw = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(gz_head)
    return raw.decode("utf-8", errors="replace").split("\n")[:-1]


def _sample(out_dir: Path, limit: int, url: str, langs: Sequence[str]) -> Tuple[List[str], int]:
    files, n = [], 0
    per = max(1, -(-limit // len(langs)))
    for lang in langs:
        lines = decode_head(http.get(url % lang, max_bytes=SAMPLE_BYTES).content)
        dest = out_dir / ("%s.sample.txt" % lang)
        k = min(per, len(lines), limit - n)
        dest.write_text("\n".join(lines[:k]) + "\n", encoding="utf-8")
        files.append(str(dest))
        n += k
    return files, n


def fetch_mono(
    out_dir: Any, limit: Optional[int], url: str, langs: Sequence[str], sample_langs: Sequence[str] = SAMPLE_LANGS
) -> Dict[str, Any]:
    """Download the per-language files of one OPUS corpus; returns the fetcher result dict.

    ``url`` has one ``%s`` for the language code. ``limit=N`` writes
    ``<lang>.sample.txt`` with the first sentences of ``sample_langs`` (N in all),
    reading only the first 1.5 MB of each gzip. ``limit=None`` downloads every
    language in ``langs`` as ``<lang>.txt.gz`` (finished files are skipped; a
    language the server does not have, 403 or 404, is reported as missing).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        files, n = _sample(out_dir, limit, url, sample_langs)
        return {"files": files, "records": n, "notes": "first sentences of %s" % ", ".join(sample_langs)}
    files, got, missing = [], 0, []
    for lang in langs:
        dest = out_dir / ("%s.txt.gz" % lang)
        if dest.exists():
            continue
        try:
            http.download(url % lang, dest, timeout=300)
        except http.FetchError as e:
            if e.status in (403, 404):
                missing.append(lang)
                continue
            raise
        got += 1
        files.append(str(dest))
    return {"files": files, "records": got, "notes": "%d language files downloaded; missing %s" % (got, missing)}
