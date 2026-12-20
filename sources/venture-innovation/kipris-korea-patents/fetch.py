"""Fetch kipris-korea-patents: Korean Intellectual Property Office (KIPO) patent and utility-model data via KIPRIS Plus.

KIPRIS Plus (https://plus.kipris.or.kr) and data.go.kr publish REST APIs for patent search, bibliographic data, abstracts
(Korean and English) and full text. Each user applies for a ServiceKey (free for development accounts, ~1,000 free
calls per month on data.go.kr endpoints). This fetcher is written against the documented endpoint family and has NOT been
run, because no key is available: check the operation names against your key's API list before the full run.
  KIPRIS_API_KEY   ServiceKey / accessKey from your KIPRIS Plus account
fetch(out_dir, limit=None)
  limit=N    -> sample: first N results of getAdvancedSearch for patents applied in 2020 (one page)
  limit=None -> year by year, page by page (numOfRows 500), resumable per year
"""

from pathlib import Path

from ofd import config, http

http.set_min_interval("plus.kipris.or.kr", 1.0)

BASE = "http://plus.kipris.or.kr/kipo-api/kipi/patUtiModInfoSearchSevice/getAdvancedSearch"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    key = config.require("KIPRIS_API_KEY", "Free key from https://plus.kipris.or.kr (sign up, then Open API application).")
    years = [2020] if limit is not None else range(1948, 2027)
    files, n = [], 0
    for y in years:
        page = 1
        while True:
            dest = out_dir / ("pat-%d-%04d.xml" % (y, page))
            if not dest.exists():
                text = http.get_text(
                    BASE,
                    params={
                        "applicationDate": "%d0101~%d1231" % (y, y),
                        "patent": "true",
                        "utility": "true",
                        "pageNo": page,
                        "numOfRows": 500,
                        "ServiceKey": key,
                    },
                )
                # KIPRIS answers HTTP 200 with an error envelope (bad key, quota used up): never store that as data
                if "<successYN>N</successYN>" in text or ("<resultCode>" in text and "<resultCode>00</resultCode>" not in text):
                    raise http.FetchError("KIPRIS error response: " + text[:300])
                dest.write_text(text, encoding="utf-8")
            else:
                text = dest.read_text(encoding="utf-8")
            files.append(str(dest))
            cnt = text.count("<item>")
            n += cnt
            if cnt < 500 or limit is not None:
                break
            page += 1
    return {"files": files, "records": n, "notes": "KIPRIS Plus advanced search pages"}
