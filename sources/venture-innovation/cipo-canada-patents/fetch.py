"""Fetch cipo-canada-patents: the Canadian Intellectual Property Office patent researcher datasets
(bibliographic data, abstracts, claims and full-text disclosures of every Canadian patent document
1869-present), published on the Open Government Portal under the Open Government Licence - Canada.

Resource list: CKAN package fe1dfbb9-0fc3-42ca-b2a9-6ca4c05dbac9 on open.canada.ca (about 150 zips
hosted at opic-cipo.ca; PT_main, PT_interested_party, PT_abstract, PT_claim, PT_disclosure,
PT_IPC_classification, PT_priority_claim, each split into patent-number ranges, in CSV and in a duplicate
TXT layout, across two snapshot folders). Only the CSV layouts are downloaded, one zip per (table, range),
newest snapshot preferred.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first ~N data rows of one remote zip of each table (Range reads, no full download)
  limit=None -> every merged CSV-layout range zip (about 76 files, 25 GB compressed, resumable)
"""

import io
import re
from pathlib import Path

from ofd import http

CKAN = "https://open.canada.ca/data/api/action/package_show"
PACKAGE = "fe1dfbb9-0fc3-42ca-b2a9-6ca4c05dbac9"
TABLES = ["PT_main", "PT_interested_party", "PT_abstract", "PT_claim", "PT_disclosure"]


def _resources():
    """CSV-layout range zips of every table, one per (table, patent-number range).

    The package keeps several snapshot folders. The newest (Patent_CSV_2024_10_11) lacks the claims for
    patents 2,700,001-3,250,000, claims 1,000,001-1,050,000 and the IPC classification tables, which only
    exist in the older Patent_CSV_2024_05_22 folder, so merge by (table, range) and prefer the newest copy.
    Skipped: the TXT-layout duplicates, the unnumbered whole-table bundles (PT_*.zip) and the data dictionary.
    """
    pkg = http.get_json(CKAN, params={"id": PACKAGE})["result"]
    urls = [r["url"] for r in pkg["resources"] if r.get("url", "").lower().endswith(".zip")]
    urls = [u for u in urls if "txt_format" not in u.lower() and "data_dictionary" not in u.lower() and "_to_" in u.rsplit("/", 1)[-1]]
    best = {}
    for u in sorted(urls, key=lambda u: u.rsplit("/", 2)[-2].lower(), reverse=True):  # newest folder first
        key = re.sub(r"_\d{4}-\d{2}-\d{2}\.zip$", "", u.rsplit("/", 1)[-1])
        best.setdefault(key, u)
    return sorted(best.values())


def _is_csv_layout(url):
    return "txt_format" not in url.lower() and "data_dictionary" not in url.lower()


def _table_of(url):
    name = url.rsplit("/", 1)[-1]
    for t in sorted(TABLES + ["PT_IPC_classification", "PT_priority_claim"], key=len, reverse=True):
        if name.startswith(t):
            return t
    return None


def _head_rows(z, rows, dest):
    """Copy the first `rows` CSV records (quote-aware) of the first member of zip z into dest."""
    info = z.infolist()[0]
    n, open_q = 0, False
    with z.open(info) as src, open(dest, "w", encoding="utf-8", newline="") as out:
        for line in io.TextIOWrapper(src, encoding="utf-8", errors="replace", newline=""):
            out.write(line)
            open_q ^= line.count('"') % 2 == 1
            if not open_q:
                n += 1
                if n > rows:
                    break
    return max(0, n - 1), info.file_size, info.compress_size


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    urls = [u for u in _resources() if _is_csv_layout(u)]
    files, records = [], 0
    if limit is not None:
        notes = []
        for t in TABLES:
            cands = [u for u in urls if _table_of(u) == t]
            if not cands:
                continue
            # smallest-numbered split is the oldest range; take the last one listed for recent patents
            url = cands[-1]
            z = http.open_remote_zip(url)
            dest = out_dir / ("%s_head.csv" % t)
            n, usize, csize = _head_rows(z, limit, dest)
            files.append(str(dest))
            records += n
            notes.append("%s: member %.0f MB inflated from %.0f MB" % (t, usize / 1e6, csize / 1e6))
        return {"files": files, "records": records, "notes": "; ".join(notes)}
    for url in urls:
        dest = out_dir / url.rsplit("/", 1)[-1]
        if not dest.exists():
            http.download(url, dest, timeout=300)
        files.append(str(dest))
    return {"files": files[:20], "records": 0, "notes": "%d zips" % len(files)}
