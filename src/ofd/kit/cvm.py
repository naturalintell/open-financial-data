"""Brazil CVM open data (dados.cvm.gov.br): nginx directory listings of zips and CSVs.

    from ofd.kit import cvm

    cvm.fetch_listing(out_dir, limit, base, dirs, files=(), sample_bytes_per_line=600, keep=20)

The portal serves plain autoindex pages. Files are zips or semicolon-separated ISO-8859-1 CSVs. Full mode saves
every file of every listed directory as-is (name = path below ``base`` with ``/`` as ``__``, existing files skipped);
sample mode takes the newest file of each directory (zips are read through HTTP Range) and keeps the first
``limit`` lines of each member. ``list_links``, ``plan_targets`` and ``head_lines`` are pure.
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .. import http

LINK = re.compile(r'href="([^"/?]+\.(?:zip|csv))"')
DEFAULT_BASE = "https://dados.cvm.gov.br/dados/"


def list_links(html: str) -> List[str]:
    """File names (zip or csv, no subdirectories or sort links) linked from a directory listing page."""
    return LINK.findall(html)


def plan_targets(listings: Sequence[Tuple[str, List[str]]], base: str, files: Sequence[str], limit: Optional[int]) -> List[str]:
    """URLs to fetch. ``listings`` holds ``(directory relative to base, file names)``; sample mode takes the last
    (newest) name per directory; ``files`` are direct paths relative to ``base`` appended after the listed ones."""
    targets: List[str] = []
    for rel, names in listings:
        links = [base + rel + n for n in names]
        targets += links[-1:] if limit is not None else links
    targets += [base + rel for rel in files]
    return targets


def local_name(url: str, base: str) -> str:
    """File name used for a full download: the URL path below ``base`` with ``/`` replaced by ``__``."""
    return url[len(base) :].replace("/", "__")


def head_lines(lines: Iterable[str], dest: Path, limit: int) -> int:
    """Write the header plus the first ``limit`` data lines to ``dest`` (UTF-8). Returns the lines written."""
    n = 0
    with open(dest, "w", encoding="utf-8") as fh:
        for i, line in enumerate(lines):
            if i > limit:
                break
            fh.write(line)
            n += 1
    return n


def sample_file(url: str, out_dir: Path, limit: int, bytes_per_line: int) -> Tuple[List[str], int]:
    """Sample one file: zips are opened remotely and each csv/txt member is cut to ``limit`` lines; a plain CSV is
    read from its first ``max(30000, bytes_per_line * limit)`` bytes. Returns (files written, lines written)."""
    name = url.rsplit("/", 1)[-1]
    out: List[str] = []
    rows = 0
    if name.endswith(".zip"):
        z = http.open_remote_zip(url)
        for member in z.namelist():
            if not member.lower().endswith((".csv", ".txt")):
                continue
            dest = out_dir / (name[:-4] + "__" + Path(member).name)
            with z.open(member) as src:
                rows += head_lines(io.TextIOWrapper(src, encoding="latin-1"), dest, limit)
            out.append(str(dest))
    else:
        dest = out_dir / name
        text = http.get(url, max_bytes=max(30000, bytes_per_line * limit)).content.decode("latin-1")
        rows += head_lines(iter(text.splitlines(True)), dest, limit)
        out.append(str(dest))
    return out, rows


def fetch_listing(
    out_dir: Any,
    limit: Optional[int],
    base: str,
    dirs: Sequence[str],
    files: Sequence[str] = (),
    sample_bytes_per_line: int = 600,
    keep: int = 20,
) -> Dict[str, Any]:
    """Fetch the files of directory listings ``dirs`` (plus direct paths ``files``), all relative to ``base``.

    The result lists the first ``keep`` files.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    got: List[str] = []
    rows = n = 0
    listings = [(rel, list_links(http.get_text(base + rel))) for rel in dirs]
    for url in plan_targets(listings, base, files, limit):
        n += 1
        if limit is None:
            dest = out_dir / local_name(url, base)
            if not dest.exists():
                http.download(url, dest)
            got.append(str(dest))
        else:
            f, r = sample_file(url, out_dir, limit, sample_bytes_per_line)
            got += f
            rows += r
    return {"files": got[:keep], "records": rows, "notes": "%d source file(s)" % n}
