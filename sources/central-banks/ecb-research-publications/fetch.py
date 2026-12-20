"""Fetch ecb-research-publications: ECB Working Paper Series (full-text PDFs with abstracts), Economic Bulletin issues and Financial Stability Reviews.

Streams (English):
  WP   https://www.ecb.europa.eu/pub/research/working-papers/html/papers-<YYYY>.include.en.html  (lazy-loaded year lists, 1999-)
         -> metadata (number, date, title, authors, abstract, JEL) + PDF /pub/pdf/scpwps/ecb.wp<N>~<hash>.en.pdf
  EB   https://www.ecb.europa.eu/press/economic-bulletin/html/all_releases.en.html -> eb<YYYYNN>.en.html issues (2016-)
  FSR  https://www.ecb.europa.eu/press/financial-stability-publications/fsr/html/index.en.html -> ecb.fsr<YYYYMM>~<hash>.en.html + PDF
PDFs are saved raw (text extraction is a later stage). index.jsonl lists every item.

fetch(out_dir, limit=None)
  limit=N    -> newest N working papers (metadata + PDF) plus about N/3 Economic Bulletin issues and N/3 FSR issues
  limit=None -> everything (about 3,000 working papers, 90 EB issues, ~25 FSRs); resumable
"""

import datetime as dt
import html as htmlmod
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.ecb.europa.eu"
WP_YEAR = BASE + "/pub/research/working-papers/html/papers-%d.include.en.html"
EB_INDEX = BASE + "/press/economic-bulletin/html/all_releases.en.html"
FSR_INDEX = BASE + "/press/financial-stability-publications/fsr/html/index.en.html"
ITEM = re.compile(r'<dt isoDate="([0-9-]+)">.*?<dd>(.*?)</dd>(?=<dt isoDate|\s*$)', re.S)


def _text(s):
    return re.sub(r"\s+", " ", htmlmod.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _parse_wp_year(frag):
    # split on each <dt isoDate=...>: every paper is one dt/dd pair
    parts = re.split(r'(?=<dt isoDate=")', frag)
    for part in parts:
        m = re.match(r'<dt isoDate="([0-9-]+)"', part)
        if not m:
            continue
        pdf = re.search(r'href="(/pub/pdf/scpwps/[^"?]+\.pdf)', part)
        if not pdf:
            continue
        num = re.search(r'class="category">\s*No\.?\s*([0-9]+)', part)
        title = re.search(r'class="title"><a[^>]*>(.*?)</a>', part, re.S)
        authors = re.findall(r'/authors/profiles/[^"]+"[^>]*>([^<]+)</a>', part)
        abstract = re.search(r"<dt>Abstract</dt><dd>(.*?)</dd>", part, re.S)
        jel = re.search(r"<dt>JEL Code</dt><dd>(.*?)</dd>", part, re.S)
        yield {
            "kind": "working-paper",
            "date": m.group(1),
            "number": num.group(1) if num else None,
            "title": _text(title.group(1)) if title else None,
            "authors": [_text(a) for a in authors],
            "abstract": _text(abstract.group(1)) if abstract else None,
            "jel": _text(jel.group(1)) if jel else None,
            "url": BASE + pdf.group(1),
        }


def _grab(url, dest):
    if dest.exists():
        return True
    try:
        http.download(url, dest)
        return True
    except http.FetchError as e:
        if e.status in (403, 404):
            return False
        raise


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    for sub in ("wp", "eb", "fsr"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    index = out_dir / "index.jsonl"
    files, n = [], 0
    with open(index, "w", encoding="utf-8") as fh:
        # working papers, newest year first
        got = 0
        for year in range(dt.date.today().year, 1998, -1):
            try:
                frag = http.get_text(WP_YEAR % year)
            except http.FetchError as e:
                if e.status == 404:
                    continue
                raise
            items = sorted(_parse_wp_year(frag), key=lambda x: x["date"], reverse=True)
            for it in items:
                if limit is not None and got >= limit:
                    break
                dest = out_dir / "wp" / ("ecb.wp%s.pdf" % it["number"])
                if _grab(it["url"], dest):
                    it["file"] = "wp/" + dest.name
                    files.append(str(dest))
                fh.write(json.dumps(it, ensure_ascii=False) + "\n")
                got += 1
                n += 1
            if limit is not None and got >= limit:
                break
        # economic bulletin issues
        eb = http.get_text(EB_INDEX)
        links = sorted(set(re.findall(r'href="(/press/economic-bulletin/html/eb[0-9]{6}\.en\.html)"', eb)), reverse=True)
        for path in links[: (max(1, limit // 3) if limit is not None else None)]:
            dest = out_dir / "eb" / path.rsplit("/", 1)[-1]
            if _grab(BASE + path, dest):
                files.append(str(dest))
                fh.write(json.dumps({"kind": "economic-bulletin", "url": BASE + path, "file": "eb/" + dest.name}) + "\n")
                n += 1
        # financial stability reviews
        fsr = http.get_text(FSR_INDEX)
        flinks = sorted(
            set(
                re.findall(
                    r'href="(/press/financial-stability-publications/fsr/(?:html|pdf)/ecb\.fsr[0-9]{6}~[0-9a-f]+\.en\.(?:html|pdf))"', fsr
                )
            ),
            reverse=True,
        )
        for path in flinks[: (max(1, limit // 3) * 2 if limit is not None else None)]:
            dest = out_dir / "fsr" / path.rsplit("/", 1)[-1]
            if _grab(BASE + path, dest):
                files.append(str(dest))
                fh.write(json.dumps({"kind": "financial-stability-review", "url": BASE + path, "file": "fsr/" + dest.name}) + "\n")
                n += 1
    return {"files": [str(index)] + files, "records": n, "notes": "working papers + economic bulletin issues + FSRs"}
