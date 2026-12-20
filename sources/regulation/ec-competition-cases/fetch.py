"""Fetch ec-competition-cases: European Commission competition case register (antitrust, mergers, state aid).

The public case search (https://competition-cases.ec.europa.eu/) is a single-page app over the Commission's corporate
search service. The app reads its search URL and public client key from its own runtime configuration file, which every
visitor's browser downloads (no account, no registration):

  GET  https://competition-cases.ec.europa.eu/assets/env-json-config.json    -> modules.odse.cs.{url,apikey}, attachmentUrl
  POST {cs.url}/search?text=***&pageNumber=N&pageSize=100&apiKey={key}       multipart form, part "query" = JSON bool query
  GET  {attachmentUrl}/{antitrust|mergers|state_aid|...}/{attachmentLink}    decision and notice PDFs on ec.europa.eu

The URL and key are read from that file at run time, not stored here. Two record kinds share the index:
  metadataType METADATA_CASE             one per case: parties, sectors, timeline, decision dates, OJ links (about 74,000)
  metadataType METADATA_CASE_ATTACHMENT  one per document of a case (about 917,000, mostly state aid award summaries)

A query returns at most 10,000 results, so the case-number part (caseNumberPart) is bisected into ranges that fit.

Output:
  cases/{AT|M|SA|InstrumentDMA|InstrumentFS}-{lo}-{hi}.jsonl         case records (index bookkeeping fields dropped)
  attachments/{inst}-{lo}-{hi}.jsonl             metadata of the English PDF documents of those cases
  pdf/{inst}/{link with / replaced by _}         the English PDFs themselves (decisions, notices, commitments)

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N/3 cases from the highest-numbered range of each of AT, M and SA, the metadata of
                N/3 English document records (from the same range), and at most N PDFs
  limit=None -> every case of every instrument and every English PDF (resumable: finished ranges and PDFs are skipped)
"""

import json
import uuid
from pathlib import Path

from ofd import http

CONFIG = "https://competition-cases.ec.europa.eu/assets/env-json-config.json"
INSTRUMENTS = ["AT", "M", "SA", "InstrumentDMA", "InstrumentFS"]  # the index codes DMA and FS cases with the Instrument prefix
FOLDER = {"AT": "antitrust", "M": "mergers", "SA": "state_aid", "InstrumentDMA": "digital_markets_act", "InstrumentFS": "foreign_subsidies"}
PAGE = 100
SAFE = 9500  # the service refuses to page past 10,000 results
MAX_PART = 1 << 20
DROP_PREFIX = ("es", "corporate-search", "datasource", "url", "metadataEnvironment")


def _config():
    cfg = http.get_json(CONFIG)["modules"]["odse"]
    return cfg["cs"]["url"].rstrip("/"), cfg["cs"]["apikey"], cfg["attachmentUrl"].rstrip("/")


def _search(cfg, query, page=1, size=PAGE):
    url, key, _ = cfg
    boundary = uuid.uuid4().hex
    body = (
        '--%s\r\nContent-Disposition: form-data; name="query"; filename="blob"\r\nContent-Type: application/json\r\n\r\n%s\r\n--%s--\r\n'
        % (boundary, json.dumps(query), boundary)
    ).encode("utf-8")
    r = http.request(
        url + "/search",
        params={"text": "***", "pageNumber": page, "pageSize": size, "apiKey": key},
        data=body,
        method="POST",
        headers={"Content-Type": "multipart/form-data; boundary=" + boundary},
        timeout=120,
    )
    return r.json()


def _base(kind, inst, extra=None):
    must = [{"term": {"metadataType": kind}}, {"term": {"caseInstrument": inst}}]
    return must + (extra or [])


def _q(must, lo, hi):
    return {"bool": {"must": must + [{"range": {"caseNumberPart": {"gte": lo, "lt": hi}}}]}}


def _ranges(cfg, must, lo=0, hi=MAX_PART):
    """Yield (lo, hi) case-number ranges holding at most SAFE results, highest numbers first."""
    n = _search(cfg, _q(must, lo, hi), 1, 1).get("totalResults") or 0
    if n == 0:
        return
    if n <= SAFE or hi - lo <= 1:
        yield lo, hi
        return
    mid = (lo + hi) // 2
    for r in _ranges(cfg, must, mid, hi):
        yield r
    for r in _ranges(cfg, must, lo, mid):
        yield r


def _rows(cfg, query, max_rows=None):
    page, got = 1, 0
    while True:
        d = _search(cfg, query, page)
        res = d.get("results") or []
        for x in res:
            yield x
            got += 1
            if max_rows is not None and got >= max_rows:
                return
        if not res or got >= (d.get("totalResults") or 0) or page * PAGE >= 10000:
            return
        page += 1


def _slim_case(x):
    md = {k: v for k, v in (x.get("metadata") or {}).items() if not k.startswith(DROP_PREFIX)}
    return {"reference": x.get("reference"), "metadata": md}


def _slim_att(x):
    md = x.get("metadata") or {}
    keys = [
        "caseNumber",
        "caseInstrument",
        "attachmentIdSequence",
        "attachmentCategory",
        "attachmentLanguage",
        "attachmentName",
        "attachmentDocumentDate",
        "attachmentSentDate",
        "attachmentPublicationBusinessDate",
        "attachmentPublicationDescription",
        "attachmentLocationType",
        "attachmentLink",
        "decisionNumber",
        "decisionAdoptionDate",
        "decisionTypes",
        "decisionCelexReference",
    ]
    return {"reference": x.get("reference"), "metadata": {k: md[k] for k in keys if k in md}}


def _first(v):
    return v[0] if isinstance(v, list) and v else v


def _write(path, rows):
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    for sub in ("cases", "attachments", "pdf"):
        (out_dir / sub).mkdir(parents=True, exist_ok=True)
    cfg = _config()
    base_url = cfg[2]
    files, n_cases, n_att, n_pdf = [], 0, 0, 0
    per_inst = None if limit is None else max(1, -(-limit // 3))
    for inst in INSTRUMENTS:
        if limit is not None and inst not in ("AT", "M", "SA"):
            continue
        case_must = _base("METADATA_CASE", inst)
        for lo, hi in _ranges(cfg, case_must):
            tag = "%s-%07d-%07d" % (inst, lo, hi)
            cdest, adest = out_dir / "cases" / (tag + ".jsonl"), out_dir / "attachments" / (tag + ".jsonl")
            if limit is None and cdest.exists() and adest.exists():
                atts = [json.loads(l) for l in adest.read_text(encoding="utf-8").splitlines() if l]
            else:
                cases = [_slim_case(x) for x in _rows(cfg, _q(case_must, lo, hi), per_inst)]
                _write(cdest, cases)
                n_cases += len(cases)
                extra = [{"term": {"attachmentLanguage": "EN"}}]
                att_must = _base("METADATA_CASE_ATTACHMENT", inst, extra)
                atts = []
                for a_lo, a_hi in _ranges(cfg, att_must, lo, hi):  # bisect again if one range holds over 10,000 documents
                    atts.extend(_slim_att(x) for x in _rows(cfg, _q(att_must, a_lo, a_hi), per_inst))
                    if per_inst is not None:
                        break
                _write(adest, atts)
                n_att += len(atts)
            if len(files) < 20:
                files.extend([str(cdest), str(adest)])
            for a in atts:
                md = a["metadata"]
                link = (_first(md.get("attachmentLink")) or "").strip()
                if not link.lower().endswith(".pdf") or _first(md.get("attachmentLocationType")) == "URLS":
                    continue
                if limit is not None and n_pdf >= limit:
                    break
                url = link if link.startswith("http") else "%s/%s/%s" % (base_url, FOLDER[inst], link)
                dest = out_dir / "pdf" / inst / link.replace("/", "_").replace(":", "_")
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    try:
                        http.download(url, dest, retries=2)
                    except http.FetchError as e:
                        if e.status in (403, 404):  # document listed but not published
                            continue
                        raise
                n_pdf += 1
                if len(files) < 20:
                    files.append(str(dest))
            if limit is not None:
                break  # sample: the highest-numbered range of each instrument only
    return {
        "files": files[:20],
        "records": n_cases + n_att,
        "notes": "%d cases, %d English document records, %d PDFs" % (n_cases, n_att, n_pdf),
    }
