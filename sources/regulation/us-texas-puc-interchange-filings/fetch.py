"""Fetch us-texas-puc-interchange-filings: every public filing in the Public Utility Commission of Texas docket system.

PUC Interchange (https://interchange.puc.texas.gov) holds, per Control Number (docket), the filings of utilities,
intervenors, ERCOT and Commission staff: rate-case applications, pre-filed direct and rebuttal testimony of expert
witnesses (cost of capital, rate base, depreciation, rate design), cost-of-service schedules, briefs, proposals for
decision and final orders, from 1990 to now. No key, no robots.txt (404), plain server-rendered HTML:
  /search/filings/?UtilityType=A&ControlNumber=<cn>&ItemMatch=Equal&DocumentType=ALL   -> all items of a docket
  /search/documents/?controlNumber=<cn>&itemNumber=<n>                                 -> document files of one item
  /Documents/<cn>_<item>_<docid>.PDF                                                   -> the file

fetch(out_dir, limit=None)
  limit=N    -> sample mode: walk SAMPLE_CNS (ten dockets, the first is Oncor's 2022 rate case), stop after N PDFs
  limit=None -> every control number from 1 to the highest in use (scanning stops after 600 consecutive empty numbers
                above 55,000), every item, every PDF; resumable (finished control numbers are listed in done.txt)

Writes filings.jsonl (one line per item: cn, item, filed, party, type, description, files) and pdf/<cn>/<name>.PDF.
When `pdftotext` (poppler) is on PATH a .txt next to each PDF is also written; the full build needs it (see
construction.steps). ZIP, DOC, XLS and TIF attachments are listed in filings.jsonl but not downloaded.
"""

import html
import json
import re
import shutil
import subprocess
from pathlib import Path

from ofd import http

BASE = "https://interchange.puc.texas.gov"
LIST = BASE + "/search/filings/"
DOCS = BASE + "/search/documents/"
SAMPLE_CNS = [53601, 35996, 43255, 47057, 52659, 24070, 25772, 18113, 46481, 51328]
MAX_PDF = 60_000_000
SAMPLE_MAX_PDF = 1_500_000
SAMPLE_PER_DOCKET = 2
EMPTY_STOP = 600
TAG = re.compile(r"<[^>]+>")


def _text(s):
    return re.sub(r"\s+", " ", html.unescape(TAG.sub(" ", s))).strip()


def list_items(cn):
    page = http.get_text(
        LIST, params={"UtilityType": "A", "ControlNumber": cn, "ItemMatch": "Equal", "DocumentType": "ALL", "SortOrder": "Ascending"}
    )
    items = []
    for row in re.findall(r"<tr.*?</tr>", page, re.S):
        m = re.search(r"itemNumber=(\d+)\"", row)
        if not m:
            continue
        cells = [_text(c) for c in re.findall(r"<td.*?</td>", row, re.S)]
        cells = [c for c in cells if c]
        if len(cells) < 5:
            continue
        items.append({"cn": cn, "item": int(m.group(1)), "filed": cells[1], "party": cells[2], "type": cells[3], "description": cells[4]})
    return items


def item_files(cn, item):
    page = http.get_text(DOCS, params={"controlNumber": cn, "itemNumber": item})
    return sorted(set(re.findall(r'href="(https://interchange\.puc\.texas\.gov/Documents/[^"]+)"', page)))


def _to_text(pdf):
    if shutil.which("pdftotext"):
        txt = pdf.with_suffix(".txt")
        if not txt.exists():
            subprocess.run(["pdftotext", "-layout", str(pdf), str(txt)], check=False, capture_output=True, timeout=300)
        return txt
    return None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    done_path = out_dir / "done.txt"
    done = set(done_path.read_text().split()) if (limit is None and done_path.exists()) else set()
    meta = open(out_dir / "filings.jsonl", "a" if limit is None else "w", encoding="utf-8")
    files, n_items, n_pdf, empty = [], 0, 0, 0
    cns = SAMPLE_CNS if limit is not None else range(1, 80000)
    for cn in cns:
        if str(cn) in done:
            continue
        items = list_items(cn)
        if not items:
            empty += 1
            if limit is None and cn > 55000 and empty >= EMPTY_STOP:
                break
            continue
        empty = 0
        docket_pdf = 0
        for it in items:
            urls = item_files(cn, it["item"])
            it["files"] = [u.rsplit("/", 1)[-1] for u in urls]
            for u in urls:
                if not u.upper().endswith(".PDF"):
                    continue
                dest = out_dir / "pdf" / str(cn) / u.rsplit("/", 1)[-1]
                if not dest.exists():
                    try:
                        if limit is not None and (http.content_length(u) or 0) > SAMPLE_MAX_PDF:
                            continue  # keep the sample small; the full run takes every PDF up to MAX_PDF
                        http.download(u, dest, max_bytes=MAX_PDF)
                    except http.FetchError:
                        continue
                _to_text(dest)
                n_pdf += 1
                docket_pdf += 1
                if len(files) < 20:
                    files.append(str(dest))
            meta.write(json.dumps(it, ensure_ascii=False) + "\n")
            n_items += 1
            if limit is not None and (n_pdf >= limit or docket_pdf >= SAMPLE_PER_DOCKET):
                break  # sample: a couple of PDFs per docket so several dockets are represented
        meta.flush()
        if limit is None:
            with open(done_path, "a") as fh:
                fh.write("%d\n" % cn)
        if limit is not None and n_pdf >= limit:
            break
    meta.close()
    return {"files": [str(out_dir / "filings.jsonl")] + files, "records": n_items, "notes": "%d items, %d PDFs" % (n_items, n_pdf)}
