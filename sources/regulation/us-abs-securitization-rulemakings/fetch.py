"""Fetch us-abs-securitization-rulemakings: Federal Register rules and proposed rules on securitisation, from the financial regulators.

A thematic slice of the Federal Register: final and proposed rules from the SEC, FDIC, OCC, Federal Reserve,
FHFA, HUD, CFPB, Treasury, CFTC, NCUA and Ginnie Mae that mention asset-backed securities, credit risk retention,
Regulation AB, mortgage-backed securities, collateralized loan obligations or covered bonds. Includes Regulation AB II
(asset-level disclosure), Rule 15Ga-1, the Dodd-Frank s.941 risk retention rule, Volcker/CLO provisions, and capital
treatment of securitisation exposures. Metadata comes from the federalregister.gov API; full text from raw_text_url.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N most recent on-topic documents (metadata plus full text); a document is on-topic
                when the full text mentions securitisation terms at least MIN_HITS times and MIN_DENSITY per 100k chars
  limit=None -> all matching documents back to 1994 (resumable: text files already saved are skipped)
"""

import json
import re
import time
from pathlib import Path

from ofd import http

API = "https://www.federalregister.gov/api/v1/documents.json"
TERMS = [
    '"asset-backed securities"',
    '"credit risk retention"',
    '"Regulation AB"',
    '"mortgage-backed securities"',
    '"collateralized loan obligation"',
    '"covered bond"',
]
AGENCIES = [
    "securities-and-exchange-commission",
    "federal-deposit-insurance-corporation",
    "comptroller-of-the-currency",
    "federal-reserve-system",
    "federal-housing-finance-agency",
    "housing-and-urban-development-department",
    "consumer-financial-protection-bureau",
    "treasury-department",
    "commodity-futures-trading-commission",
    "national-credit-union-administration",
    "government-national-mortgage-association",
]
MIN_HITS = 40  # a document must mention the topic this many times to count as about securitisation
MIN_DENSITY = 10  # ...and at least this many mentions per 100,000 characters, so long omnibus rules that only touch the topic drop out
TOPIC = re.compile(
    r"asset[- ]backed|securiti[sz]|mortgage[- ]backed|credit risk retention|covered bond|collateralized loan obligation|Regulation AB", re.I
)
FIELDS = [
    "document_number",
    "title",
    "type",
    "abstract",
    "publication_date",
    "agencies",
    "docket_ids",
    "regulation_id_numbers",
    "cfr_references",
    "page_length",
    "html_url",
    "pdf_url",
    "raw_text_url",
    "action",
    "effective_on",
    "comments_close_on",
    "significant",
    "topics",
]


def _get_text(url):
    """federalregister.gov answers 429 'High endpoint volume' when busy: back off and retry."""
    for attempt in range(6):
        try:
            return http.get_text(url, timeout=120)
        except http.FetchError as e:
            if e.status != 429 or attempt == 5:
                raise
            time.sleep(30 * (attempt + 1))


def _on_topic(text):
    hits = len(TOPIC.findall(text))
    return hits >= MIN_HITS and hits * 100000.0 / max(1, len(text)) >= MIN_DENSITY


def _search():
    docs = {}
    for term in TERMS:
        for dtype in ("RULE", "PRORULE"):
            page = 1
            while True:
                r = http.get_json(
                    API,
                    params={
                        "conditions[term]": term,
                        "conditions[type][]": dtype,
                        "conditions[agencies][]": AGENCIES,
                        "per_page": 1000,
                        "page": page,
                        "order": "newest",
                        "fields[]": FIELDS,
                    },
                )
                for d in r.get("results") or []:
                    docs[d["document_number"]] = d
                if page >= int(r.get("total_pages") or 1):
                    break
                page += 1
    return sorted(docs.values(), key=lambda d: d.get("publication_date") or "", reverse=True)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "text").mkdir(parents=True, exist_ok=True)
    docs = _search()
    if not docs:
        raise http.FetchError("Federal Register search returned no documents")
    rejected_f = out_dir / "rejected.txt"
    rejected = set(rejected_f.read_text().split()) if rejected_f.exists() else set()
    kept, files = [], []
    for d in docs:
        if limit and len(kept) >= limit:
            break
        num = d["document_number"]
        if num in rejected or not d.get("raw_text_url"):
            continue
        dest = out_dir / "text" / (num + ".txt")
        if dest.exists() and dest.stat().st_size > 0:
            text = dest.read_text(encoding="utf-8", errors="replace")
        else:
            text = _get_text(d["raw_text_url"])
        if not _on_topic(text):
            rejected.add(num)
            rejected_f.write_text("\n".join(sorted(rejected)), encoding="utf-8")
            if dest.exists():
                dest.unlink()
            continue
        if not dest.exists():
            dest.write_text(text, encoding="utf-8")
        kept.append(d)
        files.append(str(dest))
    meta = out_dir / "documents.jsonl"
    meta.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in kept), encoding="utf-8")
    return {
        "files": [str(meta)] + files[:49],
        "records": len(kept),
        "notes": "%d on-topic documents with full text, %d off-topic skipped" % (len(kept), len(rejected)),
    }
