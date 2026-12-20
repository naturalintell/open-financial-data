"""Fetch ec-have-your-say-feedback: European Commission "Have your say" initiatives, publications and public feedback.

The Have Your Say portal (ec.europa.eu/info/law/better-regulation) is a single-page app over a JSON API that the page's own
scripts call; no key is needed:

  GET brpapi/searchInitiatives?page=N&size=100&language=EN      list of initiatives (call for evidence, roadmaps, public
                                                                consultations, draft acts), about 4,200
  GET brpapi/groupInitiatives/{id}                               one initiative with all its publications (stages, dates,
                                                                legal basis, DG, feedback counts, attachment ids)
  GET api/allFeedback?publicationId={pid}&page=N&size=100       the feedback submitted to one publication: organisation,
                                                                country, user type, EU Transparency Register number (trNumber),
                                                                feedback text and attachment metadata

Output:
  initiatives/{id}.json             initiative detail as returned
  feedback/{publicationId}.jsonl    one feedback record per line (all pages)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N initiatives of the listing, and for each publication only the first page
                (100 records) of feedback
  limit=None -> every initiative and every feedback page (resumable: existing files are skipped)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://ec.europa.eu/info/law/better-regulation/"
PAGE = 100


def _initiatives(limit):
    page, seen = 0, 0
    while True:
        d = http.get_json(BASE + "brpapi/searchInitiatives", params={"page": page, "size": PAGE, "language": "EN"})[
            "initiativeResultDtoPage"
        ]
        for c in d["content"]:
            yield int(c["id"])
            seen += 1
            if limit is not None and seen >= limit:
                return
        if d.get("last") or not d["content"]:
            return
        page += 1


def _feedback(pid, dest, max_pages):
    rows, page = [], 0
    while True:
        try:
            d = http.get_json(BASE + "api/allFeedback", params={"publicationId": pid, "page": page, "size": PAGE}, retries=1)
        except http.FetchError as e:
            if e.status == 400:  # publication without public feedback (draft or withdrawn)
                break
            raise
        rows.extend(d.get("content") or [])
        page += 1
        if d.get("last") or not d.get("content") or (max_pages and page >= max_pages):
            break
    dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return len(rows)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "initiatives").mkdir(parents=True, exist_ok=True)
    (out_dir / "feedback").mkdir(parents=True, exist_ok=True)
    max_pages = 1 if limit is not None else None
    files, n_init, n_fb = [], 0, 0
    for iid in _initiatives(limit):
        dest = out_dir / "initiatives" / ("%d.json" % iid)
        if dest.exists():
            detail = json.loads(dest.read_text(encoding="utf-8"))
        else:
            detail = http.get_json(BASE + "brpapi/groupInitiatives/%d" % iid)
            dest.write_text(json.dumps(detail, ensure_ascii=False), encoding="utf-8")
        n_init += 1
        files.append(str(dest))
        for pub in detail.get("publications") or []:
            if not pub.get("totalFeedback"):
                continue
            fdest = out_dir / "feedback" / ("%s.jsonl" % pub["id"])
            if not fdest.exists():
                n_fb += _feedback(pub["id"], fdest, max_pages)
            files.append(str(fdest))
    return {"files": files[:20], "records": n_init + n_fb, "notes": "%d initiatives, %d feedback records written" % (n_init, n_fb)}
