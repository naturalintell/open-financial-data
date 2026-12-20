"""Fetch sebi-fpi-fvci-registers: SEBI registers of Foreign Venture Capital Investors (intmId 25, ~315) and
Foreign Portfolio Investors (intmId 29, ~11,660): the foreign institutional investors in Indian private and public markets.
Same AJAX endpoint as sebi-aif-register (see that fetcher for details).

Each register page (OtherAction.do?doRecognisedFpi=yes&intmId=N) pages through its records, 25 per page,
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

PAGE = "https://www.sebi.gov.in/sebiweb/other/OtherAction.do?doRecognisedFpi=yes&intmId=%d"
REGISTERS = {25: "fvci", 29: "fpi"}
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
    "Country Name": "country",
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
            rows.append(rec)
    return rows


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n_all, notes = [], 0, []
    for intm, label in REGISTERS.items():
        out = out_dir / (label + ".jsonl")
        max_pages = -(-limit // 25) if limit else 100000
        n, page, total = 0, 0, None
        with open(out, "w", encoding="utf-8") as fh:
            while page < max_pages:
                body = {
                    "nextValue": 1,
                    "next": "n",
                    "intmId": intm,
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
                text = http.request(AJAX, data=body, headers={"Referer": PAGE % intm}).text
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
        files.append(str(out))
        n_all += n
        notes.append("%s: %d rows (site total %s)" % (label, n, total))
    return {"files": files, "records": n_all, "notes": "; ".join(notes)}
