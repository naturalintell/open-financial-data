"""Fetch poland-gpw-espi-ebi-reports: Warsaw Stock Exchange (GPW) ESPI / EBI current and periodic reports of listed issuers.

https://www.gpw.pl/komunikat?geru_id=<n> serves one issuer report per sequential integer id (1 = 2004-10-06, about 502,500 =
December 2026): ESPI (regulated, Main Market) and EBI (NewConnect) reports, as an HTML page with the report text in the
element div.report-data (title, issuer, legal basis, body, signatories, English summary). Attachments (annual-report PDFs)
are linked as attachment/<name>,<stamp>,<date> but the site's WAF rejects direct requests to them, so only the report text is
fetched (the attachment names are kept in the metadata).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N report ids
  limit=None -> every id from 1 to the newest, resumable (reports.jsonl, next id in state.json)
"""

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from ofd import http

BASE = "https://www.gpw.pl/"


class _Report(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth, self.on, self.skip = 0, False, 0
        self.out, self.atts, self.h1, self._h1, self.date, self._date = [], [], [], False, [], False

    def handle_starttag(self, tag, a):
        a = dict(a)
        cls = a.get("class") or ""
        if tag == "div":
            if self.on:
                self.depth += 1
            elif "report-data" in cls:
                self.on, self.depth = True, 1
        elif tag in ("script", "style"):
            self.skip += 1
        elif tag == "h1":
            self._h1 = True
        elif tag == "span" and cls.startswith("date"):
            self._date = True
        elif tag == "a" and (a.get("href") or "").startswith("attachment/"):
            self.atts.append(a["href"])

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1
        elif tag == "h1":
            self._h1 = False
        elif tag == "span":
            self._date = False
        elif tag == "div" and self.on:
            self.depth -= 1
            self.on = self.depth > 0

    def handle_data(self, d):
        if self.skip:
            return
        if self._h1:
            self.h1.append(d)
        if self._date:
            self.date.append(d)
        if self.on:
            self.out.append(d)


def _clean(parts):
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def newest_id():
    html = http.get_text(BASE + "komunikaty")
    ids = [int(x) for x in re.findall(r"komunikat\?geru_id=(\d+)", html)]
    if not ids:
        raise http.FetchError("no report ids found on /komunikaty")
    return max(ids)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    top = newest_id()
    state_path = out_dir / "state.json"
    if limit is not None:
        ids = range(top, top - limit, -1)
        mode = "w"
    else:
        start = json.loads(state_path.read_text())["next"] if state_path.exists() else 1
        ids = range(start, top + 1)
        mode = "a"
    path = out_dir / "reports.jsonl"
    n = 0
    with open(path, mode, encoding="utf-8") as fh:
        for i in ids:
            try:
                html = http.get_text(BASE + "komunikat", params={"geru_id": i})
            except http.FetchError as e:
                if limit is None:  # keep a list of ids that failed so a later pass can retry them
                    with open(out_dir / "failed_ids.txt", "a") as ff:
                        ff.write("%d\t%s\n" % (i, str(e)[:80]))
                continue
            p = _Report()
            p.feed(html)
            body = _clean(p.out)
            if body:
                fh.write(
                    json.dumps(
                        {"id": i, "title": _clean(p.h1), "date_line": _clean(p.date), "text": body, "attachments": p.atts},
                        ensure_ascii=False,
                    )
                    + "\n"
                )
                n += 1
            if limit is None and i % 500 == 0:
                fh.flush()
                state_path.write_text(json.dumps({"next": i + 1}))
    if limit is None:
        state_path.write_text(json.dumps({"next": top + 1}))
    return {"files": [str(path)], "records": n, "notes": "%d reports, ids up to %d" % (n, top)}
