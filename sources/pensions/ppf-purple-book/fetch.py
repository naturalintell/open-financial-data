"""Fetch ppf-purple-book: UK Pension Protection Fund Purple Books (2007-present) and monthly PPF 7800 index updates.

Link discovery (pages re-read every run):
  https://www.ppf.co.uk/purple-book     annual 'Purple Book' PDFs: UK DB pension universe risk profile
  https://www.ppf.co.uk/PPF-7800-index  monthly PPF 7800 Index PDFs: funding position of about 4,900 DB schemes
Every linked .pdf whose path contains purple_book/PurpleBook/Purple-Book or /7800/ is saved raw.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N PDFs (Purple Books first, then 7800 updates), files over 8 MB skipped
  limit=None -> every linked PDF (resumable: existing files skipped)
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

PAGES = ["https://www.ppf.co.uk/purple-book", "https://www.ppf.co.uk/PPF-7800-index"]
HREF = re.compile(r'href="([^"#]+\.pdf)"', re.I)
KEEP = re.compile(r"purple[_-]?book|/7800/", re.I)


def _links():
    seen, out = set(), []
    for page in PAGES:
        html = http.get_text(page)
        for h in HREF.findall(html):
            url = urllib.parse.urljoin(page, h.replace("&amp;", "&"))
            if url not in seen and KEEP.search(url):
                seen.add(url)
                out.append(url)
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n, skipped = [], 0, 0
    for url in _links():
        if limit is not None and n >= limit:
            break
        path = urllib.parse.unquote(urllib.parse.urlparse(url).path)
        name = path.split("/-/media/PPF-Website/", 1)[-1].strip("/").replace("/", "__")
        dest = out_dir / name
        if not dest.exists():
            if limit is not None and (http.content_length(url) or 0) > 8 << 20:
                skipped += 1
                continue
            try:
                http.download(url, dest, timeout=300)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
        files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "%d PDFs (%d large skipped in sample mode)" % (n, skipped)}
