"""Fetch fac-audit-findings-and-sefa-notes-prose: single-audit narrative text from the Federal Audit Clearinghouse.

Constructed source (method "extract"). Two tables of the FAC public data hold prose written by
auditors and auditees for every single audit of an organisation spending federal awards:
  findings_text.csv   the text of each audit finding (condition, criteria, cause, effect, questioned costs)
  notes_to_sefa.csv   notes to the schedule of expenditures of federal awards (accounting policies,
                      de minimis indirect cost rate explanation, free-form content)
Rows carrying the placeholder GSA_MIGRATION or empty text are dropped.

Output: findings_text.jsonl / notes_to_sefa.jsonl, one record per row:
  {"report_id", "audit_year", "ref" (finding reference or note title), "text"}

  limit=N    -> sample mode: N rows from each table taken from four 400 kB byte ranges spread through the CSV
                (HTTP Range, no full download); same row parser as the full run.
  limit=None -> download both CSVs whole (0.26 GB and 0.74 GB), write the jsonl (resumable: skipped if present).
"""

import csv
import io
import json
import urllib.request
from pathlib import Path

from ofd import http

BASE = "https://app.fac.gov/dissemination/public-data/gsa/full/%s.csv"
TABLES = {  # table -> (text columns, ref column)
    "findings_text": (["finding_text"], "finding_ref_number"),
    "notes_to_sefa": (["accounting_policies", "rate_explained", "content"], "title"),
}
csv.field_size_limit(10**9)


def rows_to_records(reader, table):
    cols, ref = TABLES[table]
    for r in reader:
        parts = [(r.get(c) or "").strip() for c in cols]
        parts = [p for p in parts if p and p != "GSA_MIGRATION"]
        text = "\n".join(parts)
        if len(text.split()) >= 8:
            yield {"report_id": r.get("report_id"), "audit_year": r.get("audit_year"), "ref": r.get(ref), "text": text}


def _range(url, a, b):
    http.throttle(url)
    req = urllib.request.Request(url, headers={"Range": "bytes=%d-%d" % (a, b), "User-Agent": http.USER_AGENT})
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.read().decode("utf-8", "replace")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n_total = [], 0
    for table in TABLES:
        url = BASE % table
        if limit is not None:
            size = http.content_length(url)
            header = _range(url, 0, 4095).split("\n", 1)[0] + "\n"
            dest = out_dir / (table + ".sample.jsonl")
            per = max(1, limit // 4)
            with dest.open("w", encoding="utf-8") as f:
                for frac in (0.05, 0.3, 0.6, 0.9):
                    a = int(size * frac)
                    chunk = _range(url, a, a + 400_000)
                    chunk = chunk[chunk.find("\n20") + 1 :]  # first full row (report ids start with the year)
                    chunk = chunk[: chunk.rfind("\n20") + 1] if "\n20" in chunk else chunk
                    reader = csv.DictReader(io.StringIO(header + chunk))
                    for k, rec in enumerate(rows_to_records(reader, table)):
                        if k >= per:
                            break
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        n_total += 1
            files.append(str(dest))
        else:
            dest = out_dir / (table + ".jsonl")
            raw = out_dir / (table + ".csv")
            files.append(str(dest))
            if dest.exists():
                continue
            http.download(url, raw, resume=True)
            with (
                raw.open(encoding="utf-8", errors="replace", newline="") as src,
                dest.with_suffix(".part").open("w", encoding="utf-8") as f,
            ):
                for rec in rows_to_records(csv.DictReader(src), table):
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    n_total += 1
            dest.with_suffix(".part").rename(dest)
            raw.unlink()
    return {"files": files, "records": n_total, "notes": "findings_text and notes_to_sefa prose rows"}
