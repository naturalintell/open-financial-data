"""Fetch boe-inflation-attitudes-survey: Bank of England/Ipsos (from Aug 2026 Savanta) Inflation Attitudes Survey.

The survey sitemap page https://www.bankofengland.co.uk/sitemap/inflation-attitudes-survey lists every file:
quarterly summary reports (PDF, 2001-present), detailed tables and summary results (xls/xlsx), the long-run
series (long-run.xlsx), methodology notes and the two large individual-response (microdata) files.
All files are saved under files/<year>/ preserving the name.

fetch(out_dir, limit=None)
  limit=N    -> sample: the long-run series plus the N newest files, each capped at 5 MB
  limit=None -> every file, uncapped (resumable by file)
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.bankofengland.co.uk/sitemap/inflation-attitudes-survey"
EXT = r"(?:xlsx?|zip|csv|pdf|dta|ods)"


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    t = http.get_text(PAGE)
    urls = list(
        dict.fromkeys(
            re.findall(r'href="(https://www\.bankofengland\.co\.uk/-/media/[^"]*inflation-attitudes-survey[^"]*\.%s)"' % EXT, t, re.I)
        )
    )
    if limit:
        longrun = [u for u in urls if u.endswith("long-run.xlsx")]
        urls = longrun + [u for u in reversed(urls) if u not in longrun][:limit]
    files, nbytes = [], 0
    for u in urls:
        rel = u.split("inflation-attitudes-survey/", 1)[1]
        dest = out / "files" / rel.replace("%20", " ")
        if not dest.exists():
            try:
                http.download(u.replace(" ", "%20"), dest, max_bytes=5_000_000 if limit else None, resume=False)
            except http.FetchError as e:
                if e.status in (403, 404):
                    continue
                raise
        nbytes += dest.stat().st_size
        files.append(str(dest))
    return {"files": files[:20], "records": len(files), "notes": "%d files listed on the sitemap page, %d bytes" % (len(urls), nbytes)}
