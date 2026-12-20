"""Fetch sec-litigation-releases: SEC litigation releases, accounting and auditing enforcement releases (AAERs)
and administrative proceedings.

Three server-rendered Drupal list pages on www.sec.gov, 100 rows per page, zero-based ?page=N:
  litigation releases   /enforcement-litigation/litigation-releases            (~12,000 items, 121 pages)
                        release page: /enforcement-litigation/litigation-releases/lr-NNNNN (HTML text)
  AAERs                 /enforcement-litigation/accounting-auditing-enforcement-releases   (~3,350 items, 34 pages)
                        documents: /files/litigation/admin/YYYY/<release>.pdf
  administrative proc.  /enforcement-litigation/administrative-proceedings
                        documents: /files/litigation/admin/YYYY/<release>.pdf and detail pages
Each row has a date, respondent, release numbers and links to the release text/PDFs ("See Also" complaint and judgment links
are collected too). All *.sec.gov hosts need a contact address in the User-Agent: the shared http helper reads OFD_CONTACT
from .env and raises NeedsSetup if it is missing. Nothing here contains a contact address.

NOTE: written from SEC's published page structure; it could not be live-tested without OFD_CONTACT (status needs_setup).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N rows of the litigation-release list (newest first) and their release pages
  limit=None -> every page of the three lists and every linked document (resumable: existing files are skipped)
"""

import html
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.sec.gov"
LISTS = {
    "litigation-releases": "/enforcement-litigation/litigation-releases",
    "aaer": "/enforcement-litigation/accounting-auditing-enforcement-releases",
    "administrative-proceedings": "/enforcement-litigation/administrative-proceedings",
}
DOC_RE = re.compile(
    r'href="(/(?:enforcement-litigation/(?:litigation-releases|administrative-proceedings)/[^"#?]+|files/[^"#?]+\.(?:pdf|htm|html|txt)))"'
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
        rows.append({"date": date.group(1) if date else None, "text": _text(tr), "links": links})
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
    files, nrows = [], 0
    lists = {"litigation-releases": LISTS["litigation-releases"]} if limit is not None else LISTS
    for name, path in lists.items():
        meta = out_dir / (name + ".jsonl")
        rows, page, total = [], 0, None
        while True:
            html_page = http.get_text(BASE + path, params={"page": page})
            total = total or _pages(html_page)
            got = parse_list(html_page)
            rows += got
            page += 1
            if not got or page >= total or (limit is not None and len(rows) >= limit):
                break
        rows = rows[:limit] if limit is not None else rows
        meta.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(meta))
        nrows += len(rows)
        for r in rows:
            for link in r["links"]:
                f = _save(link, out_dir)
                if f:
                    files.append(f)
    return {"files": files[:60], "records": nrows, "notes": "%d list rows; %d files" % (nrows, len(files))}
