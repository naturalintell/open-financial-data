"""Fetch occ-enforcement-actions: OCC Enforcement Actions Search (apps.occ.gov/EASearch), all actions since 1989.

The search app renders a server-side HTML table (Search/Table?q=&pg=N&pgsz=N, page sizes up to 1,000; 250 is used because 1,000 takes ~36 s per page) with one row per
action: institution or individual, charter number, action type (C&D, CMP, FA, PCA ...), amount, start and termination
dates, links to the order PDFs (occ.gov/static/enforcement-actions/eaYYYY-NNN.pdf) and subject matters.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N table rows and their linked order PDFs
  limit=None -> every row (about 6,100 actions in 25 pages of 250), then every linked PDF (resumable: existing PDFs skipped)
"""

import html
import json
import re
from pathlib import Path

from ofd import http

import socket  # noqa: E402

_getaddrinfo = socket.getaddrinfo


def _ipv4_first(host, *args, **kwargs):
    """occ.gov publishes an AAAA record that black-holes connections; try IPv4 first (shared http helper has no fallback)."""
    res = _getaddrinfo(host, *args, **kwargs)
    return sorted(res, key=lambda r: r[0] != socket.AF_INET)


socket.getaddrinfo = _ipv4_first

SEARCH = "https://apps.occ.gov/EASearch/Search/Table"
PAGE = 250


def _clean(s):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s))).replace("\xa0", " ").strip()


def parse_rows(page_html):
    rows = []
    for tr in page_html.split('<tr class="show-results">')[1:]:
        tr = tr.split("</tr>")[0]
        rec = {}
        for m in re.finditer(r'<td[^>]*data-th="([^"]*)"[^>]*>(.*?)</td>', tr, re.S):
            key, cell = m.group(1), m.group(2)
            rec[key] = _clean(cell)
            links = re.findall(r"href='([^']+\.pdf)'", cell)
            if links:
                rec[key + " links"] = links
        rows.append(rec)
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    size = PAGE if limit is None else limit
    pg, rows = 0, []
    while True:
        page = http.get_text(SEARCH, params={"q": "", "pg": pg, "pgsz": size, "srt": 1, "isAdv": "false"}, timeout=240)
        got = parse_rows(page)
        rows += got
        if limit is not None or len(got) < size:
            break
        pg += 1
    rows = rows[:limit] if limit is not None else rows
    meta = out_dir / "actions.jsonl"
    meta.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    files, npdf = [str(meta)], 0
    for r in rows:
        for k, v in r.items():
            if not k.endswith(" links"):
                continue
            for u in v:
                dest = out_dir / "pdf" / u.rsplit("/", 1)[-1]
                if not dest.exists():
                    try:
                        http.download(u, dest, retries=2)
                    except http.FetchError as e:
                        if e.status != 404:
                            raise
                        continue
                files.append(str(dest))
                npdf += 1
    return {"files": files, "records": len(rows), "notes": "%d action rows, %d order PDFs" % (len(rows), npdf)}
