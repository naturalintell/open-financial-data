"""Fetch us-state-tax-appeals-decisions: written decisions of two US state tax tribunals as PDFs.

  California Office of Tax Appeals (OTA, 2018-present) and the historical State Board of Equalization (SBE) appeal opinions it
  re-published (1950s-1990s, scanned and OCR'd): every PDF linked from https://ota.ca.gov/opinions/ and from the yearly
  opinion pages it links (franchise/income tax, business tax, precedential).
  New York Division of Tax Appeal: ALJ determinations (https://www.dta.ny.gov/determinations/) and Tax Appeals Tribunal
  decisions (https://www.dta.ny.gov/decisions/), PDFs under /pdf/determinations/ and /pdf/decisions/.

fetch(out_dir, limit=None)
  limit=N    -> N PDFs in total, spread over OTA yearly pages, OTA SBE archive and NY DTA decisions/determinations
  limit=None -> every PDF (about 9,700), resumable (existing files skipped). ota.ca.gov robots.txt asks Crawl-delay: 10, so the
                full OTA crawl takes about 25 hours at 10 s per file; NY DTA has no delay.
Construction (extract): pdftotext -layout on each PDF (poppler, GPL, run outside this repo); the PDFs are text-layer files.
"""

import json
import re
import time
from pathlib import Path

from ofd import http

OTA = "https://ota.ca.gov"
DTA = "https://www.dta.ny.gov"
OTA_DELAY = 10


def _pdfs(html, base):
    out = []
    for m in re.findall(r'href="([^"]+\.pdf)"', html, flags=re.I):
        m = m.replace("&#038;", "&").replace("&amp;", "&")
        if m.startswith("/"):
            m = base + m
        if m.startswith(base) and m not in out:
            out.append(m)
    return out


def _year_pages(html):
    pages = []
    for m in re.findall(r'href="(https://ota\.ca\.gov/[a-z0-9-]+/)"', html):
        if re.search(r"(opinions|precedential|fit-)", m) and m not in pages and m != OTA + "/opinions/":
            pages.append(m)
    return pages


def _save(url, out_dir, sub, delay):
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("/")[-1])[:110]
    m = re.search(r"/uploads/sites/\d+/(\d{4})/(\d{2})/", url)
    name = (m.group(1) + m.group(2) + "_" + base) if m else base  # year+month prefix avoids same-name collisions
    dest = out_dir / sub / name
    if dest.exists():
        return dest, False
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        http.download(url, dest, timeout=120)
    except http.FetchError:
        return None, False
    if delay:
        time.sleep(delay)
    return dest, True


def _drop(u):
    low = u.lower()
    return "org-chart" in low or "errata" in low


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    index, seen = {}, set()

    def add(key, urls):
        keep = []
        for u in urls:
            if u not in seen and not _drop(u):  # each PDF once: precedential pages repeat the yearly lists
                seen.add(u)
                keep.append(u)
        index[key] = keep

    root = http.get_text(OTA + "/opinions/")
    add("ota_sbe_archive", [u for u in _pdfs(root, OTA) if "/2022/0" in u or re.search(r"sbe", u.split("/")[-1], re.I)])
    pages = _year_pages(root)
    if limit is not None:
        pages = pages[:2]
    for p in pages:
        add("ota_" + p.rstrip("/").split("/")[-1], _pdfs(http.get_text(p), OTA))
    add("dta_determinations", _pdfs(http.get_text(DTA + "/determinations/"), DTA))
    add("dta_decisions", _pdfs(http.get_text(DTA + "/decisions/"), DTA))
    (out_dir / "index.json").write_text(json.dumps({k: len(v) for k, v in index.items()}, indent=1), encoding="utf-8")
    files, n, failed = [str(out_dir / "index.json")], 0, 0
    if limit is None:
        order = [(k, u) for k, urls in index.items() for u in urls]
    else:  # sample: round robin so every group (SBE, OTA years, DTA determinations and decisions) is exercised
        order = []
        for i in range(max(len(v) for v in index.values())):
            order += [(k, v[i]) for k, v in index.items() if i < len(v)]
    for key, u in order:
        dest, new = _save(u, out_dir, key, OTA_DELAY if (key.startswith("ota_") and limit is None) else 0)
        if dest:
            n += 1
            if len(files) < 60:
                files.append(str(dest))
        else:
            failed += 1
        if limit is not None and n >= limit:
            break
    return {"files": files, "records": n, "notes": "%d PDFs (%d failed downloads); listing counts per group in index.json" % (n, failed)}
