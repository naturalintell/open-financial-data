"""Fetch open-yale-courses-economics: Open Yale Courses economics lectures with full lecture transcripts.

Open Yale Courses (oyc.yale.edu, Drupal) publishes introductory Yale courses as video and verbatim lecture
transcripts. The Economics department lists ECON 159 (Game Theory), ECON 251 (Financial Theory, Geanakoplos),
ECON 252 (Financial Markets, Shiller; 2008 and 2011 editions). Each lecture page embeds the whole transcript in
<div id="inline_content">.

fetch(out_dir, limit=None)
  limit=N    -> N lectures (spread across the courses)
  limit=None -> every lecture of every course listed under /economics (resumable: existing files skipped)
Output: txt/<course-slug>/lecture-<n>.txt with a header line (title, URL) and the transcript as plain text.
"""

import html
import re
from pathlib import Path

from ofd import http

BASE = "https://oyc.yale.edu"


def _text(fragment):
    fragment = re.sub(r"(?is)</(p|h1|h2|h3|div|li)>", "\n", fragment)
    fragment = re.sub(r"(?is)<[^>]+>", "", fragment)
    return re.sub(r"\n\s*\n+", "\n\n", html.unescape(fragment)).strip()


def _lectures():
    top = http.get_text(BASE + "/economics")
    courses = sorted(set(re.findall(r'href="(/economics/econ-\d+(?:-\d+)?)"', top)))
    found = []
    for c in courses:
        page = http.get_text(BASE + c)
        found += sorted(
            set(re.findall(r'href="(/economics/[a-z0-9-]+/lecture-\d+)"', page)),
            key=lambda p: (p.rsplit("/", 2)[-2], int(p.rsplit("-", 1)[-1])),
        )
    return list(dict.fromkeys(found))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    lectures = _lectures()
    pick = lectures
    if limit is not None and limit < len(lectures):
        step = len(lectures) / float(limit)
        pick = [lectures[int(i * step)] for i in range(limit)]
    files, words = [], 0
    for path in pick:
        slug = path.split("/")[2]
        dest = out_dir / "txt" / slug / (path.rsplit("/", 1)[-1] + ".txt")
        if not dest.exists():
            page = http.get_text(BASE + path)
            m = re.search(r'id="inline_content">(.*?)</div>\s*</div>', page, re.S)
            body = _text(m.group(1)) if m else ""
            if not body:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text("%s\n%s\n\n%s\n" % (BASE + path, "Open Yale Courses, CC BY-NC-SA 3.0", body), encoding="utf-8")
        words += len(dest.read_text(encoding="utf-8").split())
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "%d of %d lectures, %d words" % (len(files), len(lectures), words)}
