"""Fetch jct-committee-prints: Joint Committee on Taxation and other joint tax committee prints, via GovInfo (CPRT collection).

The JCT's own site (jct.gov) sits behind a Cloudflare challenge, but GovInfo hosts the official Joint Committee Prints
(Blue Books 'General Explanation of Tax Legislation Enacted in ...', 'Estimates of Federal Tax Expenditures',
'Description and Analysis of ...' pamphlets, treaty explanations, penalty/interest and simplification studies).

Discovery: https://www.govinfo.gov/sitemap/CPRT_sitemap_index.xml -> yearly sitemaps (newest first) -> package ids containing 'JPRT'.
Metadata:  https://www.govinfo.gov/metadata/pkg/<id>/mods.xml (title, date, page count)
Text:      https://www.govinfo.gov/content/pkg/<id>/html/<id>.htm for packages whose title matches tax/revenue/treaty;
           when GovInfo has no text rendering (a short stub, or an HTTP 200 'Page Not Found' page, true for about 165 of the
           217 tax prints) the PDF is fetched instead; it usually has an OCR text layer (about 2.9 GB for all of them).

fetch(out_dir, limit=None)
  limit=N    -> the N newest tax-related joint prints
  limit=None -> every tax-related joint print (about 220 prints; resumable)
"""

import json
import re
from pathlib import Path

from ofd import http

INDEX = "https://www.govinfo.gov/sitemap/CPRT_sitemap_index.xml"
MODS = "https://www.govinfo.gov/metadata/pkg/%s/mods.xml"
HTML = "https://www.govinfo.gov/content/pkg/%s/html/%s.htm"
PDF = "https://www.govinfo.gov/content/pkg/%s/pdf/%s.pdf"
TAXY = re.compile(r"\btax|revenue|treat(y|ies)|internal revenue|joint committee on taxation", re.I)


def year_sitemaps():
    urls = re.findall(r"<loc>([^<]+)</loc>", http.get_text(INDEX))
    return sorted(urls, key=lambda u: int(re.search(r"CPRT_(\d{4})_", u).group(1)), reverse=True)


def _usable_html(path):
    """GovInfo answers a missing text rendering with HTTP 200 and a 'Page Not Found' page (44 kB), or a short stub."""
    if path.stat().st_size < 6000:
        return False
    head = path.read_bytes()[:4000].decode("utf-8", errors="replace")
    return "Page Not Found | GovInfo" not in head and "TEXT NOT AVAILABLE" not in head


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "html").mkdir(parents=True, exist_ok=True)
    meta_path = out_dir / "prints.jsonl"
    seen = {}
    if meta_path.exists():
        for l in meta_path.read_text(encoding="utf-8").splitlines():
            if l.strip():
                r = json.loads(l)
                seen[r["package"]] = r
    got, files = 0, []
    with open(meta_path, "a", encoding="utf-8") as mf:
        for sm in year_sitemaps():
            ids = sorted(set(re.findall(r"CPRT-\d+JPRT\d+", http.get_text(sm))), reverse=True)
            for pid in ids:
                if limit is not None and got >= limit:
                    break
                prev = seen.get(pid)
                if prev and any((out_dir / prev[k]).exists() for k in ("html", "pdf") if prev.get(k)):
                    got += 1  # already fetched in an earlier run
                    continue
                mods = http.get_text(MODS % pid)
                title = re.search(r"<title>(.*?)</title>", mods, re.S)
                title = re.sub(r"\s+", " ", title.group(1)).strip() if title else ""
                if not TAXY.search(title):
                    continue
                date = re.search(r"<dateIssued[^>]*>(.*?)</dateIssued>", mods)
                extent = re.search(r"<extent>(.*?)</extent>", mods)
                dest = out_dir / "html" / (pid + ".htm")
                http.download(HTML % (pid, pid), dest, retries=2)
                pdf = None
                if _usable_html(dest):
                    files.append(str(dest))
                else:  # no text rendering: the PDF (usually with an OCR text layer) is the only text
                    dest.unlink()
                    dest = None
                    pdf = out_dir / "pdf" / (pid + ".pdf")
                    http.download(PDF % (pid, pid), pdf, retries=2)
                    files.append(str(pdf))
                mf.write(
                    json.dumps(
                        {
                            "package": pid,
                            "title": title,
                            "date": date.group(1) if date else "",
                            "extent": extent.group(1) if extent else "",
                            "html": ("html/%s.htm" % pid) if dest else None,
                            "pdf": ("pdf/%s.pdf" % pid) if pdf else None,
                        }
                    )
                    + "\n"
                )
                got += 1
            if limit is not None and got >= limit:
                break
    return {"files": files[:20], "records": got, "notes": "%d tax-related joint prints" % got}
