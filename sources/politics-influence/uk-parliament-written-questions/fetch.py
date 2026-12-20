"""Fetch uk-parliament-written-questions: UK Parliament written questions, answers and written ministerial statements.

Official keyless Questions and Statements API (https://questions-statements-api.parliament.uk/index.html).
  /api/writtenquestions/questions?take=100&skip=N&tabledWhenFrom=YYYY-01-01&tabledWhenTo=YYYY-12-31
  /api/writtenquestions/questions/<id>   (full answer text; the list view truncates some long answers with '...')
  /api/writtenstatements/statements?take=100&skip=N

Output: questions/<year>/page-<skip>.jsonl, statements/page-<skip>.jsonl  (one JSON object per record)
fetch(out_dir, limit=None)
  limit=N    -> N pages of 100 newest-year questions plus 1 page of statements
  limit=None -> every year 1990..current (721k questions) then all statements; resumable per page file
"""

import datetime as dt
import json
from pathlib import Path

from ofd import http

Q = "https://questions-statements-api.parliament.uk/api/writtenquestions/questions"
S = "https://questions-statements-api.parliament.uk/api/writtenstatements/statements"
TAKE = 100


def _full_answer(row, base=Q, field="answerText"):
    a = row.get(field) or ""
    if a.endswith("..."):
        try:
            row[field] = http.get_json("%s/%d" % (base, row["id"]))["value"][field]
        except http.FetchError:
            pass
    return row


def _walk(url, extra, out_dir, max_pages, full_answers, field="answerText"):
    out_dir.mkdir(parents=True, exist_ok=True)
    n, files, skip, pages = 0, [], 0, 0
    while max_pages is None or pages < max_pages:
        dest = out_dir / ("page-%07d.jsonl" % skip)
        if dest.exists():
            skip += TAKE
            pages += 1
            continue
        d = http.get_json(url, params=dict(extra, take=TAKE, skip=skip))
        rows = [r["value"] for r in d.get("results", [])]
        if not rows:
            break
        if full_answers:
            rows = [_full_answer(r, url, field) for r in rows]
        dest.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        files.append(str(dest))
        n += len(rows)
        skip += TAKE
        pages += 1
        if skip >= d.get("totalResults", 0):
            break
    return n, files


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    this_year = dt.date.today().year
    total, files = 0, []
    if limit is not None:
        n, f = _walk(
            Q,
            {"tabledWhenFrom": "%d-01-01" % this_year, "tabledWhenTo": "%d-12-31" % this_year},
            out_dir / "questions" / str(this_year),
            limit,
            True,
        )
        total += n
        files += f
        n, f = _walk(S, {}, out_dir / "statements", 1, True, "text")
        return {"files": files + f, "records": total + n, "notes": "sample: %d pages of questions + 1 of statements" % limit}
    for year in range(this_year, 1989, -1):
        n, f = _walk(
            Q, {"tabledWhenFrom": "%d-01-01" % year, "tabledWhenTo": "%d-12-31" % year}, out_dir / "questions" / str(year), None, True
        )
        total += n
        files += f
    n, f = _walk(S, {}, out_dir / "statements", None, True, "text")
    return {"files": files[:20], "records": total + n, "notes": "full run"}
