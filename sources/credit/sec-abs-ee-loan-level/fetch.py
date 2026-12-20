"""Fetch sec-abs-ee-loan-level: SEC Form ABS-EE asset-level data (Regulation AB II), Nov 2016 onward.

Issuers of registered auto, credit card, equipment, student loan, RMBS, CMBS, debt-security and
resecuritization ABS file one ABS-EE per reporting period with an EX-102 XML exhibit holding one
record per loan/lease/account/property (balances, rates, scores, delinquency, modifications ...).

Discovery uses EDGAR's quarterly form index (www.sec.gov/Archives/edgar/full-index/YYYY/QTRn/form.idx,
documented at sec.gov/os/accessing-edgar-data), then each filing folder's index.json is read for its
.xml exhibits. Needs OFD_CONTACT (SEC fair-access User-Agent): see manual_setup.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N exhibits of the newest quarter's ABS-EE filings, each capped at 2 MB
  limit=None -> every ABS-EE exhibit from 2016 Q4 to date, newest first (resumable; this is a multi-terabyte
                crawl, so run it with a date window or a worker pool; see full_fetch_notes)
"""

from pathlib import Path

from ofd import config, http
from ofd.kit import edgar

INDEX = "https://www.sec.gov/Archives/edgar/full-index/%d/QTR%d/form.idx"
FOLDER = "https://www.sec.gov/Archives/edgar/data/%s/%s/"
FIRST = (2016, 4)
SAMPLE_CAP = 2_000_000


def _abs_ee_filings(y, q):
    """Yield (cik, accession_with_dashes) for every ABS-EE (and ABS-EE/A) row of a quarter's form index."""
    text = http.get_text(INDEX % (y, q))
    seen = set()  # one filing is listed once per co-registrant (depositor and issuing entity): fetch it once
    for line in text.splitlines():
        if not line.startswith("ABS-EE"):
            continue
        parts = line.split()
        path = parts[-1]  # edgar/data/<cik>/<accession>.txt
        bits = path.split("/")
        if len(bits) == 4 and bits[-1].endswith(".txt") and bits[3] not in seen:
            seen.add(bits[3])
            yield bits[2], bits[3][:-4]


def fetch(out_dir, limit=None):
    config.require("OFD_CONTACT", "SEC requires a contact email in the User-Agent. See manual_setup in source.json.")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n = [], 0
    for y, q in edgar.quarters_newest_first(FIRST):
        try:
            filings = list(_abs_ee_filings(y, q))
        except http.FetchError as e:
            if e.status in (403, 404):
                continue
            raise
        for cik, acc in filings:
            folder = FOLDER % (cik, acc.replace("-", ""))
            try:
                listing = http.get_json(folder + "index.json")
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            for item in listing.get("directory", {}).get("item", []):
                name = item.get("name", "")
                if not name.lower().endswith(".xml") or name.lower() in ("primary_doc.xml",):
                    continue
                dest = out_dir / ("%dQ%d" % (y, q)) / cik / acc / name
                if dest.exists():
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                http.download(folder + name, dest, max_bytes=SAMPLE_CAP if limit is not None else None)
                files.append(str(dest))
                n += 1
                if limit is not None and n >= limit:
                    return {"files": files, "records": n, "notes": "sample of %dQ%d, exhibits capped at 2 MB" % (y, q)}
        if limit is not None:
            break
    return {"files": files[:20], "records": n, "notes": "%d EX-102 exhibits" % n}
