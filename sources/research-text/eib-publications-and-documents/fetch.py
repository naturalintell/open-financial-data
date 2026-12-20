"""Fetch eib-publications-and-documents: the European Investment Bank's public PDF library (investment reports,
economic papers, evaluation reports, strategies, policies, project summary sheets, consultation documents, annual
reports, EFSI/InvestEU and Fi-compass documentation), English or language-neutral files.

  Index   https://www.eib.org/sitemaps-file-pdf.xml  ->  34 section sitemaps (/en/sitemaps/dynamic/files/pdf/<section>.xml)
          each listing https://www.eib.org/files/<section>/<name>.pdf (permitted by robots.txt: sitemaps are allowed,
          /files/ is not disallowed)
  Files   https://www.eib.org/files/...pdf

Files whose name ends in a non-English language code (_fr, _de, _es, _it ...) are skipped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: N PDFs taken round robin over the sections (each capped at 15 MB)
  limit=None -> every English or neutral PDF in every section; resumable (existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

INDEX = "https://www.eib.org/sitemaps-file-pdf.xml"
LANGS = "fr de es it pt pl nl cs el hu sk sl sv ro bg da fi lt lv et ga hr mt ru ar zh tr uk sr mk sq".split()
LANG_RE = re.compile(r"[_.\-](%s)\.pdf$" % "|".join(LANGS), re.I)
SKIP_SECTIONS = ("events", "podcasts", "press", "procurement")  # slide decks, audio notes, press, tenders: low value
# declarations of interest and CVs of named board members: personal data, almost no text
SKIP_PREFIXES = ("documents/doi-bod", "documents/governing-bodies")


def _sections():
    out = []
    for loc in re.findall(r"<loc>([^<]+)</loc>", http.get_text(INDEX, timeout=60)):
        sec = loc.split("/pdf/", 1)[1][:-4] if "/pdf/" in loc else loc
        if sec.split("/")[0] in SKIP_SECTIONS or sec.startswith(SKIP_PREFIXES):
            continue
        out.append((sec, loc))
    return out


def _files(sec_url):
    urls = re.findall(r"<loc>([^<]+\.pdf)</loc>", http.get_text(sec_url, timeout=120), re.I)
    return [u for u in urls if not LANG_RE.search(u)]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    sections = [(s, _files(u)) for s, u in _sections()]
    seen, queue = set(), []
    if limit is None:
        for s, fs in sections:
            queue += [u for u in fs if not (u in seen or seen.add(u))]
    else:  # round robin across sections
        i = 0
        while len(queue) < limit and any(i < len(fs) for _, fs in sections):
            for _, fs in sections:
                if i < len(fs) and fs[i] not in seen and len(queue) < limit:
                    seen.add(fs[i])
                    queue.append(fs[i])
            i += 1
    files, n, nbytes, failed = [], 0, 0, 0
    for u in queue:
        dest = out_dir / "pdf" / u.split("/files/", 1)[1]
        try:
            if not dest.exists():
                http.download(u, dest, max_bytes=15_000_000 if limit is not None else None)
            n += 1
            nbytes += dest.stat().st_size
            if len(files) < 25:
                files.append(str(dest))
        except http.FetchError:
            failed += 1
    return {
        "files": files,
        "records": n,
        "notes": "%d PDFs, %.1f MB, %d failures, %d sections listed" % (n, nbytes / 1e6, failed, len(sections)),
    }
