"""Fetch swiss-entscheidsuche-court-decisions: Swiss federal and cantonal court decisions (entscheidsuche.ch).

entscheidsuche.ch (an independent open project) mirrors decisions of the Federal Supreme Court (CH_BGer, CH_BGE),
Federal Administrative Court (CH_BVGer), Federal Criminal Court, the Competition Commission (CH_WEKO), the data
protection commissioner and about 50 cantonal courts and tax appeal bodies as an open web directory.
  https://entscheidsuche.ch/docs/Sitemaps/<SPIDER>_<n>.xml   sitemap pages (up to 50,000 decisions each)
  https://entscheidsuche.ch/docs/<SPIDER>/<id>.json          metadata (language, date, case numbers, file reference)
  https://entscheidsuche.ch/docs/<SPIDER>/<id>.html|.pdf     decision text (HTML or PDF depending on the court)
Sitemap loc entries look like https://entscheidsuche.ch/view/<id>; the spider is the sitemap name without _<n>.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N decisions, taking CH_BVGer first, then CH_WEKO, then CH_BGer (json + text file each)
  limit=None -> every decision of every spider, resumable (existing files are skipped)
"""

import json
import re
from pathlib import Path

from ofd import http

BASE = "https://entscheidsuche.ch/docs/"
FIRST = ["CH_BVGer", "CH_WEKO", "CH_BGer"]


def _sitemaps():
    names = re.findall(r'href="([A-Za-z0-9_]+_\d+\.xml)"', http.get_text(BASE + "Sitemaps/"))
    spiders = {}
    for n in names:
        spider, num = n[:-4].rsplit("_", 1)
        spiders.setdefault(spider, []).append((int(num), n))
    order = [s for s in FIRST if s in spiders] + sorted(s for s in spiders if s not in FIRST)
    return [(s, [n for _, n in sorted(spiders[s])]) for s in order]


def _save(url, dest):
    if not dest.exists():
        http.download(url, dest, retries=2)
    return str(dest)


def _blocked():
    """Decisions the project withdrew from publication: {spider: [decision ids]}. Honoured in every run."""
    try:
        data = http.get_json(BASE + "Blockliste.json")
    except http.FetchError:
        return {}
    return {k: set(v) for k, v in data.items()} if isinstance(data, dict) else {}


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, docs = [], 0
    blocked = _blocked()
    for spider, pages in _sitemaps():
        for page in pages:
            ids = [u.rsplit("/", 1)[-1] for u in re.findall(r"<loc>([^<]+)</loc>", http.get_text(BASE + "Sitemaps/" + page))]
            for did in ids:
                if did in blocked.get(spider, ()):
                    continue
                if limit is not None and docs >= limit:
                    return {"files": files[:20], "records": docs, "notes": "%d decisions" % docs}
                meta_path = out_dir / spider / (did + ".json")
                try:
                    files.append(_save("%s%s/%s.json" % (BASE, spider, did), meta_path))
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    for kind in ("HTML", "PDF"):
                        ref = meta.get(kind)
                        if ref and ref.get("Datei"):
                            ext = "html" if kind == "HTML" else "pdf"
                            files.append(_save("%s%s" % (BASE, ref["Datei"]), out_dir / spider / (did + "." + ext)))
                    docs += 1
                except http.FetchError as e:
                    if e.status != 404:  # sitemap can list a decision that was withdrawn
                        raise
    return {"files": files[:20], "records": docs, "notes": "%d decisions" % docs}
