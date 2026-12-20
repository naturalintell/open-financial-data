"""Fetch uk-hmrc-internal-manuals: HMRC internal manuals (tax enforcement and technical guidance) from GOV.UK.

Discovery + content in one pass through the keyless GOV.UK Search API, which returns the full plain text of each manual
section in its `indexable_content` field (verified equal to the Content API body with the HTML tags removed):
  manuals:  /api/search.json?filter_document_type=hmrc_manual            (about 254 manuals)
  sections: /api/search.json?filter_manual=/hmrc-internal-manuals/<manual>&filter_format=hmrc_manual_section
            &count=1000&start=<n>&fields=...,indexable_content          (1,000 sections per request)
Output:    manuals/<manual>.jsonl, one JSON line per section (section id, title, dates, plain text).
The GOV.UK Content API (/api/content/<base_path>) additionally has each section's HTML body and links; it is one request per
section (about 85k), so it is not used here. Add it later if the HTML is needed.

fetch(out_dir, limit=None)
  limit=N    -> the first N sections across manuals (manual list order); a cut-off manual is saved as <manual>.sample.jsonl
  limit=None -> every section of every manual (about 85.7k sections in about 350 requests; resumable per manual)
"""

import json
from pathlib import Path

from ofd import http

SEARCH = "https://www.gov.uk/api/search.json"
PAGE = 1000
MAX_START = 10000  # the Search API refuses to page past this; the largest manual has about 5.4k sections
FIELDS = "link,title,description,indexable_content,public_timestamp,updated_at,hmrc_manual_section_id,manual"


def list_manuals():
    d = http.get_json(SEARCH, params={"filter_document_type": "hmrc_manual", "count": PAGE, "fields": "link,title"})
    return [(r["link"], r.get("title", "")) for r in d["results"]]


def list_sections(manual_link):
    """Yield (record, total) for every section of one manual, 1,000 per request."""
    start = 0
    seen = set()
    while True:
        d = http.get_json(
            SEARCH,
            params={
                "filter_manual": manual_link,
                "filter_format": "hmrc_manual_section",
                "count": PAGE,
                "start": start,
                "fields": FIELDS,
                "order": "title",
            },
        )
        res = d.get("results") or []
        for r in res:
            if r["link"] not in seen:  # ordering can shift if GOV.UK republishes mid-run
                seen.add(r["link"])
                yield r, d.get("total", 0)
        start += len(res)
        if not res or start >= d.get("total", 0) or start >= MAX_START:
            return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "manuals").mkdir(parents=True, exist_ok=True)
    total = 0
    files = []
    manuals = list_manuals()
    for link, mtitle in manuals:
        if limit is not None and total >= limit:
            break
        slug = link.rsplit("/", 1)[-1]
        final = out_dir / "manuals" / (slug + ".jsonl")
        sample = out_dir / "manuals" / (slug + ".sample.jsonl")
        if limit is None:
            sample.unlink(missing_ok=True)
            if final.exists():  # finished in an earlier run
                total += sum(1 for _ in open(final, encoding="utf-8"))
                files.append(str(final))
                continue
        tmp = out_dir / "manuals" / (slug + ".jsonl.part")
        n, cut = 0, False
        with open(tmp, "w", encoding="utf-8") as fh:
            for r, _ in list_sections(link):
                if limit is not None and total >= limit:
                    cut = True
                    break
                rec = {
                    "base_path": r["link"],
                    "manual": slug,
                    "manual_title": mtitle,
                    "section_id": r.get("hmrc_manual_section_id"),
                    "title": r.get("title"),
                    "description": r.get("description"),
                    "public_timestamp": r.get("public_timestamp"),
                    "updated_at": r.get("updated_at"),
                    "text": r.get("indexable_content"),
                }
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
                total += 1
        dest = sample if cut else final
        if n:
            tmp.replace(dest)
            files.append(str(dest))
        else:
            tmp.unlink(missing_ok=True)
    return {
        "files": files[:20],
        "records": total,
        "notes": "%d sections written across %d manual files (of %d manuals)" % (total, len(files), len(manuals)),
    }
