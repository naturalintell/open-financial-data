"""Fetch sec-8k-item-events: one row per Form 8-K with its EDGAR acceptance timestamp and item codes.

Built from the EDGAR bulk submissions archive (every filer's filing history):
  https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip   (CIK##########.json and CIK##########-submissions-NNN.json)
Each filing list carries parallel arrays: accessionNumber, filingDate, acceptanceDateTime (UTC, to the second), reportDate,
form, items (comma-separated 8-K item codes, e.g. "2.02,9.01"), primaryDocument. This extractor keeps only forms 8-K, 8-K/A,
8-K12B and 8-K12G3 and writes JSON lines. Item 2.02 (Results of Operations) is the earnings release; 1.01 material
agreement; 5.02 officer changes; 8.01 other events; 1.05 cyber incident; 2.01 acquisitions; 1.03 bankruptcy.

The point of the node: an exact timestamp for each corporate event (earnings dates for every issuer since about 2001, with
no vendor), joinable on CIK/ticker to prices, halts and short volume.

Needs OFD_CONTACT in .env (sec.gov rejects clients without a contact email), so it reports needs_setup until that is set.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N members of the remote zip, read through HTTP Range requests (zip not downloaded)
  limit=None -> every member; the zip is streamed through Range reads and output is sharded by 2000 members (resumable)
"""

import json
from pathlib import Path

from ofd import http

ZIP = "https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip"
FORMS = {"8-K", "8-K/A", "8-K12B", "8-K12G3", "8-K12B/A", "8-K12G3/A"}
SHARD = 2000


def _rows(doc, cik):
    """Yield 8-K rows from either a full submissions document or a continuation file."""
    filings = doc.get("filings", {}).get("recent") if "filings" in doc else doc
    if not filings or "form" not in filings:
        return
    name, tickers = doc.get("name"), doc.get("tickers")
    n = len(filings["form"])
    for i in range(n):
        if filings["form"][i] in FORMS:
            yield {
                "cik": cik,
                "name": name,
                "tickers": tickers,
                "accession": filings["accessionNumber"][i],
                "filing_date": filings["filingDate"][i],
                "accepted": filings.get("acceptanceDateTime", [None] * n)[i],
                "report_date": filings.get("reportDate", [None] * n)[i],
                "form": filings["form"][i],
                "items": filings.get("items", [""] * n)[i],
                "primary_document": filings.get("primaryDocument", [""] * n)[i],
            }


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    z = http.open_remote_zip(ZIP)
    names = [n for n in z.namelist() if n.startswith("CIK") and n.endswith(".json")]
    names.sort()
    if limit:
        names = names[:limit]
    files, total, shard_no = [], 0, 0
    for start in range(0, len(names), SHARD):
        shard = out / ("events-%05d.jsonl" % shard_no)
        shard_no += 1
        if shard.exists() and not limit:
            files.append(str(shard))
            continue
        rows = []
        for name in names[start : start + SHARD]:
            cik = name[3:13]
            doc = json.loads(z.read(name).decode("utf-8"))
            rows.extend(_rows(doc, cik))
        shard.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(shard))
        total += len(rows)
    return {"files": files[:20], "records": total, "notes": "%d members scanned, %d 8-K rows" % (len(names), total)}
