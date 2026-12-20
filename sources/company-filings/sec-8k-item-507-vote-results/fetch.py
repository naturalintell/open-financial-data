"""Fetch sec-8k-item-507-vote-results: 8-K Item 5.07 filings, the company-reported results of shareholder votes.

Since 2010 every US issuer reports annual-meeting (and special-meeting) vote outcomes on Form 8-K Item 5.07
within four business days: director elections with for/withheld/broker non-votes, auditor ratification,
say-on-pay advisory vote, say-on-frequency, shareholder proposals, each with vote counts.

Method (no full-text search needed): the EDGAR bulk submissions.zip holds one JSON per CIK whose filing arrays
include `form`, `items` (comma separated, e.g. "5.02,5.07,9.01"), `accessionNumber`, `filingDate` and
`primaryDocument`. This script lists every 8-K or 8-K/A whose items contain 5.07 into index.jsonl, then fetches
the primary document of each (small HTML).
  zip : https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip
  doc : https://www.sec.gov/Archives/edgar/data/<cik>/<accession-no-dashes>/<primaryDocument>

Needs OFD_CONTACT in .env (sec.gov rejects clients without a contact address in the User-Agent).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: scan members of the remote zip (Range reads) until N Item 5.07 filings are found
                (stops after 4000 members), fetch those N primary documents
  limit=None -> full index over all members, then every primary document (resumable; docs/ files skipped)
"""

import json
from pathlib import Path

from ofd import http

ZIP = "https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip"
DOC = "https://www.sec.gov/Archives/edgar/data/%d/%s/%s"
ITEM = "5.07"


def matches(member_json):
    """Yield dicts for 8-K filings with Item 5.07 in one submissions member (main or overflow page)."""
    cik = member_json.get("cik")
    rec = member_json.get("filings", {}).get("recent", member_json)
    forms, items = rec.get("form", []), rec.get("items", [])
    for i, f in enumerate(forms):
        if f in ("8-K", "8-K/A") and ITEM in (items[i] or "").split(","):
            yield {
                "cik": int(cik) if cik else None,
                "accession": rec["accessionNumber"][i],
                "filing_date": rec["filingDate"][i],
                "form": f,
                "items": items[i],
                "primary_document": rec["primaryDocument"][i],
            }


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "docs").mkdir(parents=True, exist_ok=True)
    z = http.open_remote_zip(ZIP)  # raises NeedsSetup without OFD_CONTACT
    names = [n for n in z.namelist() if n.endswith(".json")]
    found, scanned = [], 0
    for n in names:
        scanned += 1
        if limit and (len(found) >= limit or scanned > 4000):
            break
        with z.open(n) as fh:
            try:
                data = json.loads(fh.read())
            except ValueError:
                continue
        for m in matches(data):
            if m["cik"] is None:  # overflow pages carry no cik field: derive from the file name
                m["cik"] = int(Path(n).name[3:13])
            found.append(m)
    if limit:
        found = found[:limit]
    idx = out_dir / "index.jsonl"
    with open(idx, "w", encoding="utf-8") as fh:
        for m in found:
            fh.write(json.dumps(m) + "\n")
    files, notes = [str(idx)], []
    for m in found:
        name = "%s_%s" % (m["accession"], m["primary_document"].replace("/", "_"))
        dest = out_dir / "docs" / name
        if not dest.exists():
            try:
                http.download(DOC % (m["cik"], m["accession"].replace("-", ""), m["primary_document"]), dest)
            except http.FetchError as e:
                notes.append("%s: HTTP %s" % (m["accession"], e.status))
                continue
        files.append(str(dest))
    return {
        "files": files[:30],
        "records": len(found),
        "notes": "scanned %d zip members; %s" % (scanned, "; ".join(notes[:5]) or "no errors"),
    }
