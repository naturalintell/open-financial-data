"""Fetch nber-working-papers: the NBER working paper series (metadata and full abstracts) from NBER's own RePEc feed.

NBER publishes its series to RePEc, and RePEc serves a public rsync mirror (keyless, the documented bulk route):
    rsync://rsync.repec.org/RePEc-ReDIF/nbr/nberwo/nberwoYYYY.rdf     one ReDIF file per year of working papers
    rsync://rsync.repec.org/RePEc-ReDIF/nbr/{nberbk,nberch,nberhi,nberre,nberte}/   NBER books, chapters, historical papers
Each ReDIF-Paper record has title, authors, complete abstract, JEL codes, DOI (10.3386/wNNNNN), creation date, handle.
nber.org itself (listing API https://www.nber.org/api/v1/working_page_listing/...) times out with HTTP 504 on most
requests, and truncates abstracts to ~250 chars, so it is not used. Full-text PDFs are deliberately NOT downloaded:
NBER's terms (https://www.nber.org/subscribe/information-libraries) forbid downloading working papers en masse.

fetch(out_dir, limit=None)
  limit=N  -> sample: the min(N,3) most recent yearly files of nberwo (each about 2-3 MB)
  limit=None -> the whole nbr archive (~66 MB, 318 files), resumable (rsync only transfers changes)
"""

import re
import subprocess
from pathlib import Path

from ofd import http  # noqa: F401  (template import)

RSYNC = "rsync://rsync.repec.org/RePEc-ReDIF/nbr/"
FILTER = ["--include=*/", "--include=*.rdf", "--include=*.redif", "--exclude=*"]


def _run(cmd, timeout):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode not in (0, 23, 24):  # 23/24: files vanished on a live mirror
        raise RuntimeError("rsync failed (%d): %s" % (r.returncode, r.stderr[-500:]))
    return r.stdout


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        _run(["rsync", "-rt", "--prune-empty-dirs", "--timeout=60"] + FILTER + [RSYNC, str(out_dir) + "/"], 3600)
    else:
        listing = _run(["rsync", "--list-only", "--timeout=60", RSYNC + "nberwo/"], 120)
        years = sorted(re.findall(r"(nberwo\d{4}\.rdf)", listing))
        pick = years[-max(1, min(limit, 3, len(years))) :]
        cmd = (
            ["rsync", "-rt", "--timeout=60"]
            + ["--include=" + y for y in pick]
            + ["--exclude=*", RSYNC + "nberwo/", str(out_dir / "nberwo") + "/"]
        )
        (out_dir / "nberwo").mkdir(parents=True, exist_ok=True)
        _run(cmd, 600)
    files = sorted(p for p in out_dir.rglob("*") if p.suffix in (".rdf", ".redif") and p.is_file())
    n = sum(p.read_bytes().count(b"Template-Type: ReDIF-Paper") + p.read_bytes().count(b"Template-Type:ReDIF-Paper") for p in files)
    return {
        "files": [str(p) for p in files[:20]],
        "records": n,
        "notes": "%d ReDIF files, %d working-paper records (RePEc nbr archive)" % (len(files), n),
    }
