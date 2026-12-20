"""Fetch census-household-pulse-survey: Census Household Pulse Survey (HPS) and HTOPS public use files.

www2.census.gov/programs-surveys/demo/datasets/hhp/{year}/ holds, depending on the phase,
  wk{N}/HPS_Week{N}_PUF_CSV.zip                       2020-2022 weekly/biweekly collections (Phase 1-3)
  cycle{NN}/HPS_Phase4Cycle{NN}_PUF_CSV.zip           2024 onwards cycles
  topical/HTOPS_HPS_{yymm}_CSV.zip                    2025 onwards Household Trends and Outlook Pulse Survey
Each zip has a respondent-level PUF CSV (about 50-75k rows) and a replicate-weight CSV; SAS copies and
data dictionaries are skipped / listed in notes.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N rows of the main PUF CSV inside the newest CSV zip (Range read of the remote zip)
  limit=None -> every CSV zip under every year folder (resumable)
"""

import io
import re
from pathlib import Path

from ofd import http

B = "https://www2.census.gov/programs-surveys/demo/datasets/hhp/"


def _names(url):
    return re.findall(r'<a href="([^"?/][^"]*/?)"', http.get_text(url))


def _csv_zips():
    """[(relative path)] for every *CSV*.zip, newest year first, folders in reverse order."""
    years = sorted((y.rstrip("/") for y in _names(B) if re.fullmatch(r"\d{4}/", y)), reverse=True)
    out = []
    for y in years:
        for d in sorted((n for n in _names("%s%s/" % (B, y)) if n.endswith("/") and not n.startswith(("http", "/"))), reverse=True):
            for f in sorted(_names("%s%s/%s" % (B, y, d)), reverse=True):
                if f.lower().endswith(".zip") and "csv" in f.lower():
                    out.append("%s/%s%s" % (y, d, f))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    zips = _csv_zips()
    files, rows = [], 0
    if limit is not None:
        rel = zips[0]
        z = http.open_remote_zip(B + rel)
        members = [m for m in z.namelist() if m.lower().endswith(".csv") and "repwgt" not in m.lower() and "rep_wgt" not in m.lower()]
        member = members[0]
        dest = out_dir / Path(member).name
        with z.open(member) as src, open(dest, "w", encoding="utf-8") as fh:
            for i, line in enumerate(io.TextIOWrapper(src, encoding="utf-8-sig", errors="replace")):
                if i > limit:
                    break
                fh.write(line)
                rows += 1
        files.append(str(dest))
        return {"files": files, "records": rows, "notes": "%s; %d CSV zips in total" % (rel, len(zips))}
    for rel in zips:
        dest = out_dir / rel
        if not dest.exists():
            http.download(B + rel, dest)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d zips" % len(zips)}
