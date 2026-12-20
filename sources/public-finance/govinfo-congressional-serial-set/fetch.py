"""Fetch govinfo-congressional-serial-set: the US Congressional Serial Set, 1817-1998, as one PDF per report or document.

The Serial Set bound every House and Senate report and document: Treasury Secretary and Comptroller of the Currency annual
reports, tariff and revenue bills, bank and railroad investigations, claims, treaties, appropriations estimates. GovInfo
holds about 234k individual items (count from the API collection endpoint) as PDFs with an OCR text layer.

Keyless route used here (no api.data.gov key needed):
  index   https://www.govinfo.gov/sitemap/SERIALSET_sitemap_index.xml        one sitemap per year, 1817-1998
  year    https://www.govinfo.gov/sitemap/SERIALSET_<year>_sitemap.xml        package ids (volumes and items)
  item    https://www.govinfo.gov/content/pkg/<id>/pdf/<id>.pdf               OCR PDF of one item
Items have ids ending -<NNN>-<NNNN>-0000; ids without that suffix are whole bound volumes (up to 800 MB each, the same text
as the items) and are skipped. Text extraction is a later step: pdftotext -layout <file>.pdf (poppler, GPL, run as a binary).

fetch(out_dir, limit=None)
  limit=N    -> N items taken from years spread evenly over 1817-1998, only PDFs under 4 MB (HEAD check), plus manifest.jsonl
  limit=None -> every item of every year, PDFs saved by year (resumable: existing files skipped), manifest.jsonl per year
"""

import json
import re
from pathlib import Path

from ofd import http

INDEX = "https://www.govinfo.gov/sitemap/SERIALSET_sitemap_index.xml"
YEAR = "https://www.govinfo.gov/sitemap/SERIALSET_%s_sitemap.xml"
PDF = "https://www.govinfo.gov/content/pkg/%s/pdf/%s.pdf"
ITEM = re.compile(r"/details/(SERIALSET-\d+_\w+_\d+-\d+-\d+-\d+)$")
SAMPLE_MAX_BYTES = 4_000_000


def years():
    xml = http.get_text(INDEX)
    return sorted(set(re.findall(r"SERIALSET_(\d{4})_sitemap", xml)))


def items(year):
    xml = http.get_text(YEAR % year)
    out = []
    for loc in re.findall(r"<loc>([^<]+)</loc>", xml):
        m = ITEM.search(loc)
        if m:
            out.append(m.group(1))
    return sorted(set(out))


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ys = years()
    files, n = [], 0
    manifest = out_dir / "manifest.jsonl"
    with open(manifest, "a" if limit is None else "w", encoding="utf-8") as mf:
        if limit is not None:
            step = max(1, len(ys) // max(1, min(limit, len(ys))))
            ys = ys[::step]
        for y in ys:
            if limit is not None and n >= limit:
                break
            ids = items(y)
            took = 0
            for pid in ids:
                if limit is not None and (n >= limit or took >= 2):
                    break
                dest = out_dir / y / (pid + ".pdf")
                if dest.exists():
                    n += 1
                    continue
                if limit is not None:
                    size = http.content_length(PDF % (pid, pid))
                    if not size or size > SAMPLE_MAX_BYTES:
                        continue
                dest.parent.mkdir(exist_ok=True)
                http.download(PDF % (pid, pid), dest)
                mf.write(json.dumps({"id": pid, "year": y, "bytes": dest.stat().st_size}) + "\n")
                files.append(str(dest))
                n += 1
                took += 1
    return {"files": files[:25], "records": n, "notes": "%d item PDFs from %d year sitemaps (of 182)" % (n, len(ys))}
