"""Fetch ny-dfs-bitlicense-licensees: NYDFS virtual-currency licensing page, licensee/charter table and guidance letters.

One HTML page (https://www.dfs.ny.gov/apps_and_licensing/virtual_currency_businesses) holds: the table of every
BitLicense and limited-purpose-trust-charter holder with licence type and date granted, the Greenlist of approved
coins, voluntary-surrender notices, FAQs, and links to the industry letters (guidance, e.g. stablecoin and custody
guidance). The table is parsed into licensees.jsonl; the page and every linked virtual-currency guidance page/PDF
are saved raw.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the main page, the parsed table and the first N linked guidance documents
  limit=None -> the main page, the table and all linked guidance documents (resumable)
"""

import html
import json
import re
from pathlib import Path
from urllib.parse import urljoin

from ofd import http

PAGE = "https://www.dfs.ny.gov/apps_and_licensing/virtual_currency_businesses"
LINK_RE = re.compile(r'href="([^"#]*(?:/industry_guidance/industry_letters/|/virtual_currency_businesses/)[^"#]*)"')


def _text(fragment):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def parse_licensees(page):
    out = []
    for table in re.findall(r"<table.*?</table>", page, flags=re.S | re.I):
        rows = re.findall(r"<tr.*?</tr>", table, flags=re.S | re.I)
        for row in rows:
            cells = [_text(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, flags=re.S | re.I)]
            if len(cells) == 3 and re.match(r"^\d{4}-\d{2}", cells[2].strip("*")):
                out.append({"entity": cells[0], "licensure": cells[1], "date_granted": cells[2]})
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    page = http.get_text(PAGE, max_bytes=5_000_000)
    (out_dir / "virtual_currency_businesses.html").write_text(page, encoding="utf-8")
    rows = parse_licensees(page)
    (out_dir / "licensees.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    files = [str(out_dir / "virtual_currency_businesses.html"), str(out_dir / "licensees.jsonl")]
    links = []
    for href in LINK_RE.findall(page):
        url = urljoin(PAGE, href)
        if url != PAGE and url not in links:
            links.append(url)
    if limit is not None:
        links = links[:limit]
    docs = 0
    for url in links:
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("//", 1)[1])[:150]
        dest = out_dir / "guidance" / (name if name.endswith((".pdf", ".html")) else name + ".html")
        if not dest.exists():
            try:
                http.download(url, dest)
            except http.FetchError:
                continue
        files.append(str(dest))
        docs += 1
    return {
        "files": files,
        "records": len(rows) + docs,
        "notes": "%d licensee/charter rows, %d guidance and notice documents" % (len(rows), docs),
    }
