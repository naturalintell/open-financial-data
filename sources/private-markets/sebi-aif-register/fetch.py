"""Fetch sebi-aif-register: SEBI's register of Alternative Investment Funds (AIF categories I, II, III).

The register page (OtherAction.do?doRecognisedFpi=yes&intmId=16) pages through ~2,087 funds, 25 per page,
via an AJAX POST to /sebiweb/ajax/other/getintmfpiinfo.jsp (doDirect = zero-based page index). The
endpoint rejects requests without a Referer pointing at the register page, so the fetcher sends one.
Personal data is NOT kept: the register's contact-person and e-mail fields are dropped; only the fund
name, registration number, category (AIF1/2/3), registered and correspondence addresses and validity remain.

fetch(out_dir, limit=None)
  limit=N    -> first ceil(N/25) pages
  limit=None -> every page until a page returns no records
"""

import html
import json
import re
from pathlib import Path

from ofd import http

PAGE = "https://www.sebi.gov.in/sebiweb/other/OtherAction.do?doRecognisedFpi=yes&intmId=16"
AJAX = "https://www.sebi.gov.in/sebiweb/ajax/other/getintmfpiinfo.jsp"
BLOCK = re.compile(r"<div class='fixed-table-body card-table'>(.*?)</div></div></div>(?=<div class='fixed-table-body|\s*$|<)", re.S)
CARD = re.compile(r"<div class='card-view'><div class='title'><span>([^<]*)</span></div><div class='value[^']*'><span>([^<]*)</span>")
TOTAL = re.compile(r"(\d+) to (\d+) of (\d+) records")
KEEP = {
    "Name": "name",
    "Registration No.": "registration_no",
    "Address": "address",
    "Correspondence Address": "correspondence_address",
    "Validity": "validity",
}


def parse_page(text):
    rows = []
    for blk in text.split("<div class='fixed-table-body card-table'>")[1:]:
        rec = {}
        for k, v in CARD.findall(blk):
            k = html.unescape(k).strip()
            if k in KEEP:
                rec[KEEP[k]] = re.sub(r"\s+", " ", html.unescape(v)).strip()
        if rec.get("registration_no"):
            m = re.search(r"/AIF(\d)/", rec["registration_no"])
            rec["category"] = int(m.group(1)) if m else None
            rows.append(rec)
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "pages").mkdir(parents=True, exist_ok=True)
    out = out_dir / "aifs.jsonl"
    max_pages = -(-limit // 25) if limit else 10000
    n, page, total = 0, 0, None
    with open(out, "w", encoding="utf-8") as fh:
        while page < max_pages:
            body = {
                "nextValue": 1,
                "next": "n",
                "intmId": 16,
                "contPer": "",
                "name": "",
                "regNo": "",
                "email": "",
                "location": "",
                "exchange": "",
                "affiliate": "",
                "alp": "",
                "doDirect": page,
                "intmIds": "",
            }
            text = http.request(AJAX, data=body, headers={"Referer": PAGE}).text
            rows = parse_page(text)
            m = TOTAL.search(text)
            if m:
                total = int(m.group(3))
            if not rows:
                break
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
                n += 1
            page += 1
            if total and n >= total:
                break
    return {"files": [str(out)], "records": n, "notes": "register total reported by site: %s; pages fetched: %d" % (total, page)}
