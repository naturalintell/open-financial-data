"""Fetch china-cninfo-announcements: CNINFO (Juchao, run by Shenzhen Securities Information) disclosure search.

CNINFO is the CSRC-designated disclosure site for all Shanghai, Shenzhen and Beijing listed companies
(annual/interim/quarterly reports, board and shareholder-meeting notices, prospectuses, bond notices ...).
Endpoint: POST https://www.cninfo.com.cn/new/hisAnnouncement/query (form data, as used by the public search page).
Documents live at https://static.cninfo.com.cn/<adjunctUrl>.

Output: meta/YYYY-MM-DD.jsonl (one JSON line per announcement). PDFs saved under docs/ only if env
CNINFO_DOWNLOAD_DOCS=1 (about 8M files); sample mode always downloads 5 PDFs.

fetch(out_dir, limit=None)
  limit=N    -> sample: newest day(s), at most N metadata rows (paging 30 per request) + 5 PDFs
  limit=None -> every day from 2001-01-01 (plus 1995-2000 year windows) to today, newest first, resumable
"""

import datetime as dt
import json
from pathlib import Path

from ofd import config, http

API = "https://www.cninfo.com.cn/new/hisAnnouncement/query"
STATIC = "https://static.cninfo.com.cn/"
REFERER = "https://www.cninfo.com.cn/new/commonUrl/pageOfSearch?url=disclosure/list/search"
START = dt.date(2001, 1, 1)
PAGE = 30


def _page(window, page):
    return http.request(
        API,
        data=dict(
            pageNum=page,
            pageSize=PAGE,
            column="szse",
            tabName="fulltext",
            plate="",
            stock="",
            searchkey="",
            secid="",
            category="",
            trade="",
            seDate=window,
            sortName="",
            sortType="",
            isHLtitle="true",
        ),
        headers={"Referer": REFERER},
    ).json()


def _window(window, cap=None):
    rows, page = [], 1
    while True:
        d = _page(window, page)
        batch = d.get("announcements") or []
        rows += batch
        if not batch or not d.get("hasMore") or (cap and len(rows) >= cap):
            return rows[:cap] if cap else rows
        page += 1


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "meta").mkdir(parents=True, exist_ok=True)
    want_docs = config.get("CNINFO_DOWNLOAD_DOCS") == "1"
    day = dt.date.today()
    total, files, docs = 0, [], 0
    while day >= START and (limit is None or total < limit):
        # sample runs cap rows per day and today's list is still growing: do not cache those as final days
        partial = limit is not None or day == dt.date.today()
        path = out_dir / "meta" / (day.isoformat() + (".partial.jsonl" if partial else ".jsonl"))
        if partial and path.exists():
            path.unlink()
        if not path.exists():
            w = "%s~%s" % (day.isoformat(), day.isoformat())
            rows = _window(w, cap=(limit - total) if limit else None)
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        else:
            rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]
        if rows:
            total += len(rows)
            files.append(str(path))
            for r in rows:
                url = r.get("adjunctUrl")
                if url and ((limit is not None and docs < 5 and (r.get("adjunctSize") or 0) < 1500) or (limit is None and want_docs)):
                    dest = out_dir / "docs" / url
                    if not dest.exists():
                        try:
                            http.download(STATIC + url, dest)
                        except http.FetchError:
                            continue
                    docs += 1
                    files.append(str(dest))
        day -= dt.timedelta(days=1)
    return {"files": files[:30], "records": total, "notes": "%d announcements, %d documents downloaded" % (total, docs)}
