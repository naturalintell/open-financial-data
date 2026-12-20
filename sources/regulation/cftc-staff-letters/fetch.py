"""Fetch cftc-staff-letters: CFTC staff no-action, exemptive and interpretative letters (cftc.gov).

  list:  https://www.cftc.gov/LawRegulation/CFTCStaffLetters/letters.htm?page=N   (10 letters per page, newest first)
  pdf:   https://www.cftc.gov/csl/{number}/download                              (the letter)
         https://www.cftc.gov/csl/{number}/request_letter/{k}/download           (the incoming request, when present)

Output: letters.jsonl (number, type, division, regulation parts, tags, issuance date, description, requesters,
file names) and pdf/{number}.pdf plus pdf/{number}_request{k}.pdf. PDFs are saved raw; text extraction is a later stage.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest letters (letter PDF and request letters)
  limit=None -> every page of the list (about 96 pages) and every PDF (resumable: existing files skipped)
"""

import html
import json
import re
from pathlib import Path

from ofd import http

LIST = "https://www.cftc.gov/LawRegulation/CFTCStaffLetters/letters.htm"
ROOT = "https://www.cftc.gov"


def _field(block, label):
    m = re.search(r"<b>%s</b>:\s*(.*?)<br\s*/?>" % re.escape(label), block, re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip() if m else None


def _parse(page_html):
    out = []
    for row in re.findall(r"<tr>\s*<td headers=\"view-title-table-column\".*?</tr>", page_html, re.S):
        num = re.search(r'href="/csl/([^/"]+)/download"', row)
        if not num:
            continue
        out.append(
            {
                "number": num.group(1),
                "letter_type": _field(row, "Letter Type"),
                "division": _field(row, "Division"),
                "regulation_parts": _field(row, "Regulation Parts"),
                "tags": _field(row, "Tags"),
                "issuance_date": (re.search(r'datetime="([^"]+)"', row) or [None, None])[1],
                "description": _field(row, "Description"),
                "requesters": html.unescape((re.search(r"Requester\(s\): </b>\s*([^<]*)", row) or [None, ""])[1]).strip() or None,
                "request_letters": re.findall(r'href="(/csl/[^"]+/request_letter/\d+/download)"', row),
            }
        )
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    files, rows, page = [], [], 0
    while True:
        batch = _parse(http.get_text(LIST, params={"page": page}))
        if not batch:
            break
        for r in batch:
            if limit and len(rows) >= limit:
                break
            safe = r["number"].replace("/", "_")
            targets = [("/csl/%s/download" % r["number"], out_dir / "pdf" / (safe + ".pdf"))]
            for i, path in enumerate(r["request_letters"]):
                targets.append((path, out_dir / "pdf" / ("%s_request%d.pdf" % (safe, i))))
            for path, dest in targets:
                if not dest.exists():
                    try:
                        http.download(ROOT + path, dest, retries=2)
                    except http.FetchError as e:
                        if e.status in (404, 403):
                            continue
                        raise
                if len(files) < 20:
                    files.append(str(dest))
            rows.append(r)
        if limit and len(rows) >= limit:
            break
        page += 1
    (out_dir / "letters.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return {"files": files, "records": len(rows), "notes": "%d staff letters" % len(rows)}
