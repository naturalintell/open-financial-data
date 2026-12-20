"""Fetch sec-trading-suspensions: SEC trading suspensions (orders suspending trading in a security).

Server-rendered Drupal list page on www.sec.gov, zero-based ?page=N, rows of date / respondent / release numbers with links to the
order PDFs (/files/litigation/suspensions/<year>/34-<n>.pdf). All *.sec.gov hosts need a contact address in the User-Agent: the shared http helper reads OFD_CONTACT from .env and
raises NeedsSetup if it is missing. Nothing here contains a contact address.

NOTE: written from SEC's published page structure and the sibling fetcher sec-litigation-releases; it could not be live-tested
without OFD_CONTACT (status needs_setup). After setting OFD_CONTACT, run ./ofd test sec-trading-suspensions and check parse_list against the live markup.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows of the list (newest first) and their linked documents
  limit=None -> every page of the list and every linked document (resumable: existing files are skipped)
"""

import html
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.sec.gov"
LIST = "/enforcement-litigation/trading-suspensions"
DOC_RE = re.compile(
    r'href="(?:https://www\.sec\.gov)?(/(?:enforcement-litigation/trading-suspensions/[^"#?]+|files/[^"#?]+\.(?:pdf|htm|html|txt)))"'
)


def _text(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).strip()


def parse_list(page):
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        links = list(dict.fromkeys(DOC_RE.findall(tr)))
        if not links:
            continue
        date = re.search(r'datetime="([^"]+)"', tr)
        txt = _text(tr)
        if date:
            d = date.group(1)
        else:  # list shows "Oct. 14, 2026" / "June 11, 2026"
            m = re.search(r"([A-Z][a-z]{2,8}\.? \d{1,2}, \d{4})", txt)
            d = m.group(1) if m else None
        rows.append({"date": d, "text": txt, "links": links})
    return rows


def _pages(first):
    nums = [int(n) for n in re.findall(r"[?&]page=(\d+)", first)]
    return (max(nums) if nums else 0) + 1


def _save(path, out_dir):
    dest = out_dir / "docs" / path.strip("/").replace("/", "__")
    if not dest.suffix:
        dest = dest.with_name(dest.name + ".html")
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            http.download(BASE + path, dest, retries=2)
        except http.FetchError as e:
            if e.status in (403, 404):
                return None
            raise
    return str(dest)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows, page, total = [], 0, None
    while True:
        html_page = http.get_text(BASE + LIST, params={"page": page})
        total = total or _pages(html_page)
        got = parse_list(html_page)
        rows += got
        page += 1
        if not got or page >= total or (limit is not None and len(rows) >= limit):
            break
    rows = rows[:limit] if limit is not None else rows
    meta = out_dir / "sec-trading-suspensions.jsonl"
    meta.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    files = [str(meta)]
    for r in rows:
        for link in r["links"]:
            f = _save(link, out_dir)
            if f:
                files.append(f)
    return {"files": files[:60], "records": len(rows), "notes": "%d list rows; %d files" % (len(rows), len(files))}
