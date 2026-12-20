"""Fetch legistar-municipal-legislation: city and county legislative records from the keyless Granicus Legistar Web API.

For each open client (a city or county that hosts its council records on Legistar and has not put its API behind a token):
  GET https://webapi.legistar.com/v1/<client>/matters?$top=1000&$skip=<n>&$orderby=MatterId   every ordinance, resolution,
      budget action, contract approval, clerk file (title, type, body, status, dates, cost, requester)
  GET .../matters/<MatterId>/versions and .../matters/<MatterId>/texts/<MatterTextId>   the legislative text itself
      (MatterTextPlain: ordinance, resolution and bond-reimbursement wording), straight from the API
  GET .../matters/<MatterId>/attachments   staff reports, fiscal notes, contracts, studies, as links
  the attachment PDFs, but ONLY from hosts whose robots.txt allows it. legistar2.granicus.com, where most clients keep their
  attachments, answers "User-agent: * / Disallow: /", so those PDFs are NOT collected (their links stay in the matter record).
  Text extraction of the PDFs that are collected is a later step: pdftotext.
Appointments, personnel orders, claims and complaints (MatterTypeName containing Appointment, Personnel, Claim, Complaint:
individual people) are skipped: not corpus material.

fetch(out_dir, limit=None)
  limit=N    -> first N non-appointment matters of Seattle (newest first), with texts, attachment lists and up to 3 PDFs each
  limit=None -> every matter of every client in CLIENTS (resumable per matter), texts, attachment lists, permitted PDFs under 15 MB
"""

import json
import urllib.robotparser
from urllib.parse import urlparse
from pathlib import Path

from ofd import http

API = "https://webapi.legistar.com/v1/%s/%s"
# Clients verified keyless on 2026-12-11 (HTTP 200 without token). Others (nyc, chicago, austin, lacity, portland, houston ...)
# answer "Access Denied" or need a token from the city clerk.
CLIENTS = [
    "seattle",
    "kingcounty",
    "sfgov",
    "oakland",
    "denver",
    "boston",
    "sanjose",
    "nashville",
    "baltimore",
    "columbus",
    "phoenix",
    "stpaul",
    "longbeach",
    "fresno",
    "sacramento",
    "milwaukee",
    "pittsburgh",
    "detroit",
    "miamidade",
]
SKIP_TYPES = ("ppointment", "ersonnel", "laim", "omplaint")  # matters about named private individuals or employees
MAX_PDF = 15_000_000
PAGE = 1000


_ROBOTS = {}


def pdf_allowed(url):
    """True when the host's robots.txt lets a generic crawler fetch this URL (a missing robots.txt allows it)."""
    u = urlparse(url)
    host = u.scheme + "://" + u.netloc
    if host not in _ROBOTS:
        rp = urllib.robotparser.RobotFileParser()
        try:
            rp.parse(http.get_text(host + "/robots.txt").splitlines())
        except Exception as e:  # 404 means no rules; any other failure is treated as disallowed
            rp = None if " 404 " in str(e) or "HTTP 404" in str(e) else False
        _ROBOTS[host] = rp
    rp = _ROBOTS[host]
    if rp is None:
        return True
    return bool(rp) and rp.can_fetch("*", url)


def matter_texts(client, matter_id):
    """Legislative text versions of one matter, from the API (no PDF involved)."""
    out = []
    try:
        versions = http.get_json(API % (client, "matters/%d/versions" % matter_id))
    except Exception:
        return out
    for v in versions:
        try:
            t = http.get_json(API % (client, "matters/%d/texts/%s" % (matter_id, v["Key"])))
        except Exception:
            continue
        plain = (t.get("MatterTextPlain") or "").strip()
        if plain:
            out.append({"version": t.get("MatterTextVersion"), "text": plain})
    return out


def matters(client, newest_first=False, limit=None):
    skip = 0
    while True:
        rows = http.get_json(
            API % (client, "matters"), params={"$top": PAGE, "$skip": skip, "$orderby": "MatterId desc" if newest_first else "MatterId"}
        )
        if not rows:
            return
        for r in rows:
            yield r
        skip += len(rows)
        if limit is not None and skip >= limit * 3:
            return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    clients = CLIENTS[:1] if limit is not None else CLIENTS
    files, n, npdf = [], 0, 0
    for c in clients:
        cdir = out_dir / c
        (cdir / "pdf").mkdir(parents=True, exist_ok=True)
        mfile = cdir / ("matters.sample.jsonl" if limit is not None else "matters.jsonl")
        done = set()
        if limit is None and mfile.exists():
            done = {json.loads(l)["MatterId"] for l in open(mfile, encoding="utf-8")}
        with open(mfile, "a" if limit is None else "w", encoding="utf-8") as fh:
            for m in matters(c, newest_first=limit is not None, limit=limit):
                if any(w in (m.get("MatterTypeName") or "") for w in SKIP_TYPES) or m["MatterId"] in done:
                    continue
                atts = http.get_json(API % (c, "matters/%d/attachments" % m["MatterId"]))
                m["attachments"] = [
                    {k: a.get(k) for k in ("MatterAttachmentId", "MatterAttachmentName", "MatterAttachmentHyperlink")} for a in atts
                ]
                m["texts"] = matter_texts(c, m["MatterId"])
                got = 0
                for a in atts:
                    h = a.get("MatterAttachmentHyperlink") or ""
                    if not h.lower().endswith(".pdf") or (limit is not None and got >= 3) or not pdf_allowed(h):
                        continue
                    dest = cdir / "pdf" / ("%d_%s" % (m["MatterId"], h.rsplit("/", 1)[-1]))
                    if not dest.exists():
                        size = http.content_length(h)
                        if size and size > MAX_PDF:
                            continue
                        http.download(h, dest)
                    got += 1
                    npdf += 1
                    files.append(str(dest))
                fh.write(json.dumps(m, ensure_ascii=False) + "\n")
                n += 1
                if limit is not None and n >= limit:
                    break
        files.insert(0, str(mfile))
    return {"files": files[:25], "records": n, "notes": "%d matters, %d PDFs from %d client(s)" % (n, npdf, len(clients))}
