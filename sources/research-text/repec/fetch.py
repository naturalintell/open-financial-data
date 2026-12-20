"""Fetch repec: RePEc (Research Papers in Economics) metadata, ReDIF format, from the official rsync mirror.

RePEc is ~2,400 publisher archives (working-paper series, journals, books, software); each series is a set of
ReDIF text files (Template-Type: ReDIF-Paper / ReDIF-Article ...) with title, authors, abstract, JEL codes,
keywords, DOI, file-URL (the open full text when the publisher provides it) and handle (RePEc:<archive>:<series>:<id>).

Official bulk route (RePEc asks users NOT to scrape ideas.repec.org): rsync://rsync.repec.org/RePEc-ReDIF/
    https://rsync.repec.org/  and  https://ideas.repec.org/getdata.html
This fetcher shells out to the system `rsync` (stdlib subprocess; no pip installs) with a filter that keeps only
*.rdf / *.redif metadata files (no PDFs, no media).

fetch(out_dir, limit=None)
  limit=N  -> sample: N small archives from SAMPLE_ARCHIVES (e.g. bis, ecb, nbr, boe) are mirrored
  limit=None -> the whole tree (resumable: rsync only transfers what changed)
"""

import subprocess
from pathlib import Path

from ofd import http  # noqa: F401  (kept for the template)

RSYNC = "rsync://rsync.repec.org/RePEc-ReDIF/"
SAMPLE_ARCHIVES = ["bis", "ecb", "boe", "imf", "wbk", "nbr"]
FILTER = ["--include=*/", "--include=*.rdf", "--include=*.redif", "--exclude=*"]


def _rsync(src, dest, timeout):
    dest.mkdir(parents=True, exist_ok=True)
    cmd = ["rsync", "-rt", "--prune-empty-dirs", "--timeout=60"] + FILTER + [src, str(dest) + "/"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode not in (0, 23, 24):  # 23/24: partial transfer (files vanished) is normal on a live mirror
        raise RuntimeError("rsync failed (%d): %s" % (r.returncode, r.stderr[-500:]))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        _rsync(RSYNC, out_dir, timeout=60 * 60 * 24)
    else:
        for a in SAMPLE_ARCHIVES[: max(1, min(limit, len(SAMPLE_ARCHIVES)))]:
            _rsync(RSYNC + a + "/", out_dir / a, timeout=240)
    files = sorted(p for p in out_dir.rglob("*") if p.is_file() and p.suffix in (".rdf", ".redif"))
    n = 0
    for p in files:
        n += p.read_bytes().count(b"Template-Type:")
    return {
        "files": [str(p) for p in files[:20]],
        "records": n,
        "notes": "%d ReDIF files, %d Template-Type records (papers/articles/series/archives)" % (len(files), n),
    }
