"""Fetch eu-parliament-open-data-meps: every Member of the European Parliament (all terms) with memberships, roles and committees.

API v2 (keyless): https://data.europarl.europa.eu/api/v2/
  meps?limit&offset      id list of every MEP since 1952 (person/<id>)
  meps/<id>              full record: birth date, gender, every membership (term, country, political group, committee, role)
  corporate-bodies       committees, delegations, political groups and other bodies (the org/<id> targets of memberships)

fetch(out_dir, limit=None)
  limit=N    -> N MEPs with full detail records, plus the first N corporate bodies
  limit=None -> all MEPs (one detail request each, resumable by skipping existing records) and all corporate bodies
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://data.europarl.europa.eu/api/v2/"
FMT = {"format": "application/ld+json"}


def _listing(path, limit):
    out, offset, size = [], 0, 1000 if limit is None else limit
    while True:
        d = http.get_json(BASE + path, params=dict(FMT, limit=size, offset=offset))
        rows = d.get("data") or []
        out.extend(rows)
        if limit is not None or len(rows) < size:
            return out
        offset += size


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meps = _listing("meps", limit)
    bodies = _listing("corporate-bodies", limit)
    (out_dir / "corporate_bodies.jsonl").write_text("".join(json.dumps(b, ensure_ascii=False) + "\n" for b in bodies), encoding="utf-8")
    det = out_dir / "meps_detail.jsonl"
    seen = set()
    if limit is None and det.exists():
        for line in det.read_text(encoding="utf-8").splitlines():
            try:
                seen.add(json.loads(line)["identifier"])
            except (ValueError, KeyError):
                pass
    n = 0
    with open(det, "a" if limit is None else "w", encoding="utf-8") as fh:
        for m in meps:
            ident = str(m.get("identifier"))
            if ident in seen:
                continue
            d = http.get_json(BASE + "meps/" + ident, params=FMT)
            for rec in d.get("data") or []:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
            if limit is not None and n >= limit:
                break
    return {
        "files": [str(det), str(out_dir / "corporate_bodies.jsonl")],
        "records": n + len(bodies),
        "notes": "%d MEP detail records, %d corporate bodies; %d MEP ids listed" % (n, len(bodies), len(meps)),
    }
