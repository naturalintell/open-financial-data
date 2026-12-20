"""Fetch uk-parliament-hansard-parlparse: UK Parliament Hansard as structured XML (mySociety / TheyWorkForYou parlparse).

https://www.theyworkforyou.com/pwdata/scrapedxml/<set>/<file>.xml - the open dataset behind TheyWorkForYou, built by the
parlparse project (https://github.com/mysociety/parlparse). Speech-level XML with speaker ids that link to MPs and Lords:
  debates (Commons), lordspages (Lords), westminhall, standing (public bill committees), wrans / lordswrans (written
  answers), wms / lordswms (written ministerial statements), divisionsonly / lordsdivisionsonly (votes),
  regmem (Register of Members' Financial Interests), plus Scottish Parliament (sp*, regmem-scotparl), Senedd,
  Northern Ireland Assembly (ni) and London Mayor's Questions.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest files from each of debates, lordspages, wrans and regmem
  limit=None -> every file of every set in SETS, newest first (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

BASE = "https://www.theyworkforyou.com/pwdata/scrapedxml/"
SETS = [
    "debates",
    "lordspages",
    "westminhall",
    "standing",
    "wrans",
    "lordswrans",
    "wms",
    "lordswms",
    "divisionsonly",
    "lordsdivisionsonly",
    "regmem",
    "sp",
    "sp-written",
    "sp-questions",
    "sp-motions",
    "regmem-scotparl",
    "ni",
    "regmem-ni",
    "regmem-senedd-en",
    "london-mayors-questions",
]
SAMPLE_SETS = ["debates", "lordspages", "wrans", "regmem"]


def _listing(name):
    html = http.get_text(BASE + name + "/")
    return sorted(set(re.findall(r'href="([^"?/]+\.xml)"', html)), reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, n = [], 0
    for name in SAMPLE_SETS if limit is not None else SETS:
        for i, fn in enumerate(_listing(name)):
            if limit is not None and i >= limit:
                break
            dest = out_dir / name / fn
            if not dest.exists():
                try:
                    http.download(BASE + name + "/" + fn, dest)
                except http.FetchError as e:
                    if e.status in (403, 404):
                        continue
                    raise
            n += 1
            if len(files) < 20:
                files.append(str(dest))
    return {"files": files, "records": n, "notes": "%d XML files" % n}
