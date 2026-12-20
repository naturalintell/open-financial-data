"""Fetch voteview: Voteview (UCLA) roll-call votes, members and DW-NOMINATE ideology scores, 1st Congress to present.

Files under https://voteview.com/static/data/out/ (the same ones behind the site's download page):
  members/HSall_members.csv       one row per member per Congress: ids (icpsr, bioguide), party, state, NOMINATE dims
  rollcalls/HSall_rollcalls.csv   one row per roll call: date, bill number, vote question, description, tallies
  votes/HSall_votes.csv           one row per member per roll call: cast code and probability (about 700 MB)
  parties/HSall_parties.csv       party-level ideology by Congress

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N kilobytes of each file (HTTP Range), cut at a row boundary
  limit=None -> complete files (resumable via .part files)
"""

from pathlib import Path

from ofd import http

BASE = "https://voteview.com/static/data/out/"
FILES = ["members/HSall_members.csv", "rollcalls/HSall_rollcalls.csv", "parties/HSall_parties.csv", "votes/HSall_votes.csv"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    for rel in FILES:
        dest = out_dir / Path(rel).name
        if limit is None:
            if not dest.exists():
                http.download(BASE + rel, dest)
        else:
            raw = http.get(BASE + rel, max_bytes=limit * 1024).content
            if b"\n" in raw:
                raw = raw[: raw.rindex(b"\n") + 1]
            dest.write_bytes(raw)
        rows += max(0, dest.read_bytes().count(b"\n") - 1) if limit is not None else 0
        files.append(str(dest))
    return {"files": files, "records": rows, "notes": "limit = KiB per file in sample mode"}
