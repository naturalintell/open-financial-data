"""Fetch ec-have-your-say: European Commission 'Have your say' initiatives, consultations and feedback.

For each initiative tagged with a finance topic (FINANCE, ECFIN, TAX, CONSUM, COMP):
  - initiatives/<id>.json        initiative + publications (consultation questionnaires, roadmaps,
                                 draft acts) from brpapi/groupInitiatives, officer contact fields removed
  - feedback/<publicationId>.jsonl   one JSON line per published respondent feedback (organisation,
                                 EU Transparency Register number, country, user type, attachments)
  - attachments/<documentId>.<ext>   the feedback PDFs / letters (original files)

fetch(out_dir, limit=None)
  limit=N    -> sample: first N initiatives that have feedback, 40 feedback rows and 4 attachments each
  limit=None -> every finance-topic initiative, all feedback pages, all attachments (resumable)
"""

import json
from pathlib import Path

from ofd import http

BASE = "https://ec.europa.eu/info/law/better-regulation"
TOPICS = ["FINANCE", "ECFIN", "TAX", "CONSUM", "COMP"]
DROP = {"authorName", "authorSurname", "authorMail", "authorPhoneNumber", "surveyContactMail"}


def _initiatives(topic):
    page = 0
    while True:
        d = http.get_json(BASE + "/brpapi/searchInitiatives", params={"size": 100, "page": page, "language": "en", "topic": topic})[
            "initiativeResultDtoPage"
        ]
        for row in d["content"]:
            yield int(row["id"])
        page += 1
        if page >= d["totalPages"]:
            return


def _feedback_pages(pub_id, page_size, max_rows):
    page, rows = 0, 0
    while True:
        d = http.get_json(
            BASE + "/api/allFeedback",
            params={
                "publicationId": pub_id,
                "keywords": "",
                "language": "EN",
                "page": page,
                "size": page_size,
                "sort": "dateFeedback,DESC",
            },
        )
        yield from d["content"]
        rows += len(d["content"])
        page += 1
        if page >= d["totalPages"] or (max_rows and rows >= max_rows):
            return


def fetch(out_dir, limit=None):
    out = Path(out_dir)
    for sub in ("initiatives", "feedback", "attachments"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    seen, done, fb_rows, att_n, files = set(), 0, 0, 0, []
    for topic in TOPICS:
        for iid in _initiatives(topic):
            if iid in seen:
                continue
            seen.add(iid)
            if limit is not None and done >= limit:
                break
            ipath = out / "initiatives" / ("%d.json" % iid)
            g = http.get_json(BASE + "/brpapi/groupInitiatives/%d" % iid)
            if not any(p.get("totalFeedback") for p in g.get("publications", [])):
                continue  # nothing to collect for planning-only records; metadata is in the search index
            for p in g.get("publications", []):
                for k in DROP:
                    p.pop(k, None)
            ipath.write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
            files.append(str(ipath))
            done += 1
            for p in g["publications"]:
                if not p.get("totalFeedback"):
                    continue
                fpath = out / "feedback" / ("%d.jsonl" % p["id"])
                rows = []
                if not fpath.exists():
                    try:
                        rows = list(_feedback_pages(p["id"], 100, 40 if limit else None))
                    except http.FetchError as e:
                        if e.status != 400:  # 400 = publication whose feedback is not served (e.g. consultation still open)
                            raise
                        continue
                    fpath.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
                else:
                    rows = [json.loads(l) for l in fpath.read_text(encoding="utf-8").splitlines()]
                fb_rows += len(rows)
                files.append(str(fpath))
                got = 0
                for r in rows:
                    for a in r.get("attachments") or []:
                        if limit is not None and got >= 4:
                            break
                        ext = Path(a.get("fileName") or "x.pdf").suffix or ".pdf"
                        dest = out / "attachments" / (a["documentId"] + ext)
                        if not dest.exists():
                            try:
                                http.download(
                                    BASE + "/api/download/" + a["documentId"], dest, max_bytes=3_000_000 if limit else None, resume=False
                                )
                            except http.FetchError:
                                continue
                        got += 1
                        att_n += 1
                        files.append(str(dest))
        if limit is not None and done >= limit:
            break
    return {
        "files": files[:20],
        "records": fb_rows,
        "notes": "%d initiatives with feedback, %d feedback rows, %d attachments" % (done, fb_rows, att_n),
    }
