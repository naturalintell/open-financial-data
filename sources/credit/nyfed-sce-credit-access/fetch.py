"""Fetch nyfed-sce-credit-access: NY Fed Survey of Consumer Expectations Credit Access Survey.

Every four months (February, June, October) the SCE asks households about credit applications in the past 12 months
(credit cards, mortgages, auto loans, refinancing, limit increases), whether they were rejected, discouraged from applying,
and expectations for future credit access. Two Excel workbooks: aggregate series (about 120 KB) and respondent-level
microdata (about 20 MB), plus the questionnaire PDF and chart glossary.

fetch(out_dir, limit=None)
  limit is ignored: four files in total (about 21 MB).
"""

import re
from pathlib import Path

from ofd import http

PAGE = "https://www.newyorkfed.org/microeconomics/sce/credit-access"
HOST = "https://www.newyorkfed.org"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    html = http.get_text(PAGE)
    hrefs = sorted(set(re.findall(r'href="(/medialibrary/interactives/sce/[^"]+\.(?:xlsx|xls|pdf))"', html)))
    wanted = [h for h in hrefs if "credit-access" in h or "sce_ca" in h]
    if not wanted:
        raise http.FetchError("no credit-access download links found", 200, PAGE)
    files = []
    for h in wanted:
        dest = out_dir / h.rsplit("/", 1)[-1]
        if not dest.exists():
            http.download(HOST + h, dest, max_bytes=60_000_000)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d files: %s" % (len(files), ", ".join(Path(f).name for f in files))}
