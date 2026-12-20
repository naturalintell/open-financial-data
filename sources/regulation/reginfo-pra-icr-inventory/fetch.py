"""Fetch reginfo-pra-icr-inventory: OIRA Paperwork Reduction Act information collection XML reports.

Each report is one XML file from reginfo.gov (/public/do/PRAXML?type=...):
  inventory   every active ICR: OMB control number, agency, form numbers, authorizing statutes
              (USC title/section, public law, statute at large), CFR citations, burden hours/cost,
              Dodd-Frank flag (about 100 MB)
  pending     ICRs currently under OIRA review
  concluded   ICRs concluded recently
  expiration  ICRs approaching expiration

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N MB of the inventory (truncated XML) plus the three small reports
  limit=None -> the four complete reports (resumable: existing files are skipped)
Note: the XML carries agency contact names and addresses; drop AgencyContact when parsing.
"""

from pathlib import Path

from ofd import http

URL = "https://www.reginfo.gov/public/do/PRAXML"
TYPES = ["inventory", "pending", "concluded", "expiration"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    for t in TYPES:
        dest = out_dir / ("pra_%s.xml" % t)
        cap = limit * 1_000_000 if (limit and t == "inventory") else None
        if not dest.exists():
            r = http.download(URL, dest, params={"type": t}, max_bytes=cap, timeout=300)
            notes.append("%s %d bytes%s" % (t, r["bytes"], " (truncated)" if r.get("truncated") else ""))
        n = dest.read_bytes().count(b"<InformationCollectionRequest>")
        records += n
        files.append(str(dest))
    return {"files": files, "records": records, "notes": "; ".join(notes)}
