"""Fetch imf-elibrary-working-papers: IMF working papers and the other IMF publication series (metadata + abstracts).

imf.org and elibrary.imf.org sit behind Akamai bot protection (403 for scripted clients, including their MARC
download page), so full-text PDFs and the eLibrary MARC dump are NOT fetched here. The IMF itself publishes
its series metadata to RePEc, and RePEc serves a public rsync mirror: rsync://rsync.repec.org/RePEc-ReDIF/imf/
Each ReDIF record has title, authors, abstract, JEL codes, keywords, DOI/IMF stock number and the file URL.
Series: imfwpa (Working Papers), imfdps, imfeci, imfhtn, imfops, imfpdp, imfpps, imfscr (Country Reports),
imfsdn, imfsns, imfspn, imftlt, imftnm.

fetch(out_dir, limit=None)
  limit=N  -> sample: only the imfwpa series (one 14 MB ReDIF file), the whole file is 14 MB
  limit=None -> the whole imf/ tree.
"""

import subprocess
from pathlib import Path

from ofd import http  # noqa: F401

RSYNC = "rsync://rsync.repec.org/RePEc-ReDIF/imf/"
FILTER = ["--include=*/", "--include=*.rdf", "--include=*.redif", "--exclude=*"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    src = RSYNC if limit is None else RSYNC + "imfwpa/"
    dest = out_dir if limit is None else out_dir / "imfwpa"
    dest.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(
        ["rsync", "-rt", "--prune-empty-dirs", "--timeout=60"] + FILTER + [src, str(dest) + "/"],
        capture_output=True,
        text=True,
        timeout=1800,
    )
    if r.returncode not in (0, 23, 24):
        raise RuntimeError("rsync failed (%d): %s" % (r.returncode, r.stderr[-500:]))
    files = sorted(p for p in out_dir.rglob("*") if p.suffix in (".rdf", ".redif"))
    n = sum(p.read_bytes().count(b"Template-Type:ReDIF-Paper") + p.read_bytes().count(b"Template-Type:ReDIF-Book") for p in files)
    return {"files": [str(p) for p in files[:20]], "records": n, "notes": "%d ReDIF files, %d paper/book records" % (len(files), n)}
