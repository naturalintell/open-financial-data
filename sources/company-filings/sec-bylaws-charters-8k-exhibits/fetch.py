"""Fetch sec-bylaws-charters-8k-exhibits: corporate charters and bylaws filed as EX-3.x exhibits to 8-K Item 5.03.

Item 5.03 ("Amendments to Articles of Incorporation or Bylaws; Change in Fiscal Year") requires a company to
file the amended certificate of incorporation or bylaws, normally as exhibit 3.1 / 3.2 (also 3.3 ...).
That is how forum-selection, supermajority, proxy-access, advance-notice, poison-pill and dual-class provisions
become public text. Charters and bylaws also appear as exhibits to S-1, 10-K and 10-Q filings (lead).

Method: EDGAR bulk submissions.zip lists, per CIK, each 8-K with its `items`; for those with Item 5.03 the
complete submission text file is downloaded and every <DOCUMENT> whose <TYPE> starts with EX-3 is extracted.
  zip : https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip
  txt : https://www.sec.gov/Archives/edgar/data/<cik>/<accession-with-dashes>.txt

Needs OFD_CONTACT in .env (SEC requires a contact address in the User-Agent).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: scan zip members until N Item 5.03 filings are found (max 4000 members), extract
  limit=None -> every Item 5.03 8-K and 8-K/A (resumable: filings already extracted are skipped)
"""

import json
import re
from pathlib import Path

from ofd import http

ZIP = "https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip"
TXT = "https://www.sec.gov/Archives/edgar/data/%d/%s.txt"
ITEM = "5.03"
DOCRE = re.compile(r"<DOCUMENT>\s*<TYPE>(EX-3[^\s<]*)(.*?)</DOCUMENT>", re.S | re.I)


def matches(member_json):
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
            }


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "exhibits").mkdir(parents=True, exist_ok=True)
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
            if m["cik"] is None:
                m["cik"] = int(Path(n).name[3:13])
            found.append(m)
    if limit:
        found = found[:limit]
    idx = out_dir / "index.jsonl"
    with open(idx, "w", encoding="utf-8") as fh:
        for m in found:
            fh.write(json.dumps(m) + "\n")
    files, n_ex, notes = [str(idx)], 0, []
    for m in found:
        marker = out_dir / "exhibits" / (m["accession"] + ".done")
        if marker.exists():
            continue
        try:
            text = http.get_text(TXT % (m["cik"], m["accession"]))
        except http.FetchError as e:
            notes.append("%s: HTTP %s" % (m["accession"], e.status))
            continue
        for typ, body in DOCRE.findall(text):
            dest = out_dir / "exhibits" / ("%s_%s.txt" % (m["accession"], typ.replace("/", "_")))
            dest.write_text(body, encoding="utf-8", errors="replace")
            files.append(str(dest))
            n_ex += 1
        marker.write_text("")
    return {
        "files": files[:30],
        "records": n_ex,
        "notes": "%d Item 5.03 filings, %d EX-3 exhibits; scanned %d members; %s"
        % (len(found), n_ex, scanned, "; ".join(notes[:5]) or "no errors"),
    }
