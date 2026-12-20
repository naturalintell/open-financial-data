"""Fetch mit-ocw-econ-finance: MIT OpenCourseWare economics (14.*) and finance/accounting (15.4xx to 15.5xx) courses.

Course list: https://ocw.mit.edu/sitemap.xml (one sub-sitemap per course). Each course has a download page whose link
points at the course zip (lecture notes, problem sets, exams as PDF, plus lecture transcripts as .vtt). The zips are
read with HTTP Range requests (http.open_remote_zip), extracting only .pdf and .vtt members, so videos and the
site-template files are never transferred.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N text members, starting from the finance courses (15.401 etc.)
  limit=None -> every selected course (about 130), resumable (existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

HOST = "https://ocw.mit.edu"
WANT = re.compile(r"^(14-|15-(4[0-5]\d|48[13]|5[0-3]\d))")
EXT = (".pdf", ".vtt")


def courses():
    xml = http.get_text(HOST + "/sitemap.xml")
    slugs = re.findall(r"<loc>https://ocw\.mit\.edu/courses/([^/<]+)/sitemap\.xml</loc>", xml)
    sel = sorted(s for s in slugs if WANT.match(s))
    # finance and accounting (15-) first, so a small sample is on-topic
    return [s for s in sel if s.startswith("15-")] + [s for s in sel if s.startswith("14-")]


def zip_url(slug):
    html = http.get_text("%s/courses/%s/download/" % (HOST, slug))
    m = re.search(r'href="(https://ocw\.mit\.edu/courses/%s/[^"]+\.zip)"' % re.escape(slug), html)
    return m.group(1) if m else None


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, skipped, total, done_courses = [], [], 0, 0
    for slug in courses():
        if limit is not None and len(files) >= limit:
            break
        url = zip_url(slug)
        if not url:
            continue
        try:
            z = http.open_remote_zip(url)
            members = [i for i in z.infolist() if i.filename.lower().endswith(EXT)]
        except Exception as e:  # zip missing or not range-readable
            skipped.append("skipped %s: %s" % (slug, e))
            continue
        done_courses += 1
        for info in members:
            if limit is not None and len(files) >= limit:
                break
            dest = out_dir / slug / info.filename.replace("/", "__")
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src:
                    dest.write_bytes(src.read())
            files.append(str(dest))
            total += dest.stat().st_size
    return {
        "files": files[:60],
        "records": len(files),
        "notes": "%d courses touched, %.1f MB of PDF/VTT text members, %d courses skipped %s"
        % (done_courses, total / 1e6, len(skipped), skipped[:3]),
    }
