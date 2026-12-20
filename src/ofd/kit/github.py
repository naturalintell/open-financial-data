"""GitHub repositories as tarballs: download one, write out the files you want.

Repositories are read from ``codeload.github.com`` (a plain file download, not
the rate-limited REST API), streamed with ``tarfile``, and only files that match a
filter are written under ``<out_dir>/<owner>__<repo>/<path>``.

A *repo spec* is a tuple ``(owner/repo, path prefixes, extensions, max file bytes,
excluded path fragments)``; an empty prefix ``("",)`` matches every path.

Pure functions: ``tarball_url``, ``repo_relpath``, ``strip_data_uris``,
``extract_tarball``. Network: ``fetch_repos`` (through ``ofd.http``).
"""

from __future__ import annotations

import json
import re
import tarfile
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ofd import http

# inline base64 images bloat markdown and html
DATA_URI = re.compile(rb"data:[a-z]+/[a-z0-9.+-]+;base64,[A-Za-z0-9+/=\s]{200,}")
TEXT_SUFFIXES = (".md", ".mdx", ".html")

RepoSpec = Tuple[str, Sequence[str], Sequence[str], int, Sequence[str]]


def tarball_url(repo: str, ref: str = "HEAD") -> str:
    """codeload URL of ``owner/repo`` at ``ref`` (``HEAD``, ``refs/heads/<branch>``, ...)."""
    return "https://codeload.github.com/%s/tar.gz/%s" % (repo, ref)


def repo_relpath(member_name: str) -> Optional[str]:
    """Path of a tar member inside the repository (the archive's top folder removed).

    Returns None for a path that would escape the destination folder (absolute,
    drive-prefixed such as ``C:/x`` or ``C:x``, or containing a ``..`` part), which callers must skip.
    """
    rel = member_name.split("/", 1)[1] if "/" in member_name else member_name
    if member_name.startswith(("/", "\\")) or rel.startswith(("/", "\\")) or ".." in rel.replace("\\", "/").split("/"):
        return None
    if re.match(r"^[A-Za-z]:", member_name) or re.match(r"^[A-Za-z]:", rel):
        return None
    return rel


def strip_data_uris(data: bytes) -> bytes:
    """Replace inline base64 data URIs with a short marker."""
    return DATA_URI.sub(b"[inline image removed]", data)


def extract_tarball(
    tar_path: Any,
    prefixes: Sequence[str],
    exts: Sequence[str],
    max_file: int,
    exclude: Sequence[str],
    dest_root: Any,
    limit: Optional[int] = None,
) -> List[Tuple[str, int]]:
    """Stream a (possibly truncated) tar.gz and write the matching files under ``dest_root``.

    A file matches when its repository path starts with one of ``prefixes``, ends
    with one of ``exts`` (case-insensitive), contains none of ``exclude`` and is at
    most ``max_file`` bytes. Members whose path would leave ``dest_root`` are
    refused. ``limit`` stops after that many files and tolerates a truncated
    archive (sample mode); with ``limit=None`` a truncated archive raises.
    Returns ``[(path, bytes written), ...]``.
    """
    prefixes, exts, exclude = tuple(prefixes), tuple(exts), tuple(exclude)
    dest_root = Path(dest_root)
    got: List[Tuple[str, int]] = []
    try:
        with tarfile.open(tar_path, "r|gz") as tf:
            for m in tf:
                if not m.isfile():
                    continue
                rel = repo_relpath(m.name)
                if rel is None:
                    continue
                if prefixes and not rel.startswith(prefixes):
                    continue
                if exts and not rel.lower().endswith(exts):
                    continue
                if any(x in rel for x in exclude):
                    continue
                if m.size > max_file:
                    continue
                data = tf.extractfile(m).read()
                if rel.lower().endswith(TEXT_SUFFIXES):
                    data = strip_data_uris(data)
                dest = dest_root / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                got.append((rel, len(data)))
                if limit is not None and len(got) >= limit:
                    break
    except (EOFError, tarfile.ReadError, zlib.error):
        if limit is None:
            raise  # a full run must not silently accept a truncated download
        # sample mode reads only the head of the tarball: keep what was read
    return got


def fetch_repos(
    out_dir: Any, repos: Sequence[RepoSpec], sample_bytes: int, limit: Optional[int] = None, ref: str = "HEAD"
) -> Dict[str, Any]:
    """Download and filter every repo in ``repos``; returns the fetcher result dict.

    ``limit=N`` keeps the first N matching files per repo and reads only the first
    ``sample_bytes`` of each tarball. ``limit=None`` is the full run: a repo
    that finished is recorded in ``<slug>.done`` and skipped on the next run.
    Writes ``manifest.jsonl`` (repo, path, bytes per file).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, manifest, total = [], [], 0
    for repo, prefixes, exts, max_file, exclude in repos:
        slug = repo.replace("/", "__")
        dest_root = out_dir / slug
        done = out_dir / (slug + ".done")
        if limit is None and done.exists():
            for line in done.read_text(encoding="utf-8").splitlines():
                p, b = line.rsplit("\t", 1)
                files.append(str(dest_root / p))
                manifest.append({"repo": repo, "path": p, "bytes": int(b)})
                total += int(b)
            continue
        tar_path = out_dir / "_tmp" / (slug + ".tar.gz")
        http.download(
            tarball_url(repo, ref),
            tar_path,
            max_bytes=sample_bytes if limit is not None else None,
            resume=limit is None,
        )
        got = extract_tarball(tar_path, prefixes, exts, max_file, exclude, dest_root, limit)
        tar_path.unlink()
        for p, b in got:
            files.append(str(dest_root / p))
            manifest.append({"repo": repo, "path": p, "bytes": b})
            total += b
        if limit is None:
            done.write_text("".join("%s\t%d\n" % (p, b) for p, b in got), encoding="utf-8")
    (out_dir / "manifest.jsonl").write_text("".join(json.dumps(m) + "\n" for m in manifest), encoding="utf-8")
    return {
        "files": [*files[:25], str(out_dir / "manifest.jsonl")],
        "records": len(files),
        "notes": "%d text files, %.2f MB from %d repos" % (len(files), total / 1e6, len(repos)),
    }
