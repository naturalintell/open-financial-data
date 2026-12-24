"""Fetch sec-no-action-letters: SEC staff no-action, interpretive and exemptive letters, with the SEC's own indexes.

Needs OFD_CONTACT in .env (SEC fair-access policy: a contact email in the User-Agent; sent to sec.gov only).

SEC reorganised its site in 2024; letters live under several hubs, each a listing page whose links point at the letter files.
Hub pages, checked against Internet Archive copies of sec.gov:
  https://www.sec.gov/rules-regulations/no-action-interpretive-exemptive-letters                          master index
  https://www.sec.gov/rules-regulations/no-action-interpretive-exemptive-letters/division-corporation-finance-no-action
  https://www.sec.gov/rules-regulations/no-action-interpretive-exemptive-letters/division-trading-markets-no-action
  https://www.sec.gov/investment/investment-management-no-action-letters
  https://www.sec.gov/rules-regulations/shareholder-proposals/2024-2025-no-action-responses-issued-under-exchange-act-rule-14a-8
  https://www.sec.gov/divisions/corpfin/cf-noaction/14a-8.shtml   (Rule 14a-8 shareholder-proposal letters, by year)
Letter files are PDF/HTM/TXT under /files/, /divisions/*/ and /rules-regulations/. The crawler follows each hub one level
(hub -> sub-index pages on the same section -> letter files) and downloads every .pdf/.htm/.txt letter it finds.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N letter files found
  limit=None -> every letter reachable from the hubs (resumable: existing files are skipped)
"""

import re
from pathlib import Path
from urllib.parse import urljoin, urlparse

from ofd import http

SEC = "https://www.sec.gov"
HUBS = [
    SEC + "/rules-regulations/no-action-interpretive-exemptive-letters",
    SEC + "/rules-regulations/no-action-interpretive-exemptive-letters/division-corporation-finance-no-action",
    SEC + "/rules-regulations/no-action-interpretive-exemptive-letters/division-trading-markets-no-action",
    SEC + "/rules-regulations/no-action-interpretive-exemptive-letters/division-investment-management-staff-no-action-interpretive-letters",
    SEC + "/investment/investment-management-no-action-letters",
    SEC + "/rules-regulations/shareholder-proposals/incoming-no-action-requests-under-exchange-act-rule-14a-8",
    SEC + "/rules-regulations/shareholder-proposals/2024-2025-no-action-responses-issued-under-exchange-act-rule-14a-8",
    SEC + "/divisions/corpfin/cf-noaction/14a-8.shtml",
    SEC + "/divisions/marketreg/mr-noaction.shtml",
    SEC + "/divisions/investment/im-noaction.shtml",
]
HREF = re.compile(r'href="([^"#]+)"', re.I)
EXT = re.compile(r"\.(pdf|txt|htm|html|shtml)$", re.I)
AREA = re.compile(r"no-?action|/interps/|/divisions/(?:corpfin|marketreg|investment)/|/files/(?:corpfin|tm|im)/", re.I)
DATED = re.compile(r"\d{6}")  # letters carry a MMDDYY date in the slug; index pages do not


def is_letter(url):
    """True for a letter document (PDF/TXT/HTM, or the extensionless HTML pages SEC uses since 2024), not an index page."""
    path = urlparse(url).path
    ext = EXT.search(path)
    if ext:
        return bool(AREA.search(path)) and (ext.group(1).lower() != "shtml" or bool(DATED.search(path)))
    return bool(re.search(r"no-?action|14a-8", path, re.I) and DATED.search(path))


SUBINDEX = re.compile(r"no-action|noaction|14a-8|interpretive|exemptive", re.I)


def _links(html, base):
    for h in HREF.findall(html):
        url = urljoin(base, re.sub(r"\s+", "", h.replace("&amp;", "&")))  # some hrefs carry stray spaces or line breaks
        if urlparse(url).netloc.endswith("sec.gov"):
            yield url.split("?")[0]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    seen_pages, seen_files, files, n, missing = set(), set(), [], 0, 0
    queue = [(h, 0) for h in HUBS]
    while queue:
        page, depth = queue.pop(0)
        if page in seen_pages:
            continue
        seen_pages.add(page)
        try:
            html = http.get_text(page)
        except http.FetchError as e:
            if e.status == 404:
                continue
            raise
        for url in _links(html, page):
            if is_letter(url):
                if url in seen_files:
                    continue
                seen_files.add(url)
                if limit is not None and n >= limit:
                    return {"files": files, "records": n, "notes": "sample of %d letters" % n}
                dest = out_dir / urlparse(url).path.lstrip("/")
                if not EXT.search(dest.name):
                    dest = dest.with_name(dest.name + ".html")  # extensionless letter pages
                if not dest.exists():
                    try:
                        http.download(url, dest)
                    except http.FetchError as e:
                        if e.status in (301, 302, 403, 404, 410):
                            missing += 1  # a dead link on an index page (some old letters redirect to themselves)
                            continue
                        raise
                n += 1
                if len(files) < 20:
                    files.append(str(dest))
            elif depth < 2 and SUBINDEX.search(url) and url not in seen_pages:
                queue.append((url, depth + 1))
    return {"files": files, "records": n, "notes": "%d letters from %d index pages; %d linked letters missing on sec.gov" % (n, len(seen_pages), missing)}
