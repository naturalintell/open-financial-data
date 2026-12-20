"""Fetch occ-risk-perspective-and-derivatives-reports: two OCC periodic publications.

1. Quarterly Report on Bank Trading and Derivatives Activities (1995 Q4 to present, ~126 editions): bank derivatives
   notional amounts, credit exposure, trading revenue, concentration among the largest dealers; each edition is an
   HTML page plus a PDF and an XML data file (dqNYY.xml) with the tables.
2. Semiannual Risk Perspective (spring and fall, 2012 to present, 30 editions): the OCC's assessment of key risks to
   national banks and federal savings associations (credit, operational, compliance, interest-rate and liquidity risk),
   HTML summary page plus the full report PDF.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the newest N editions of each publication (HTML page plus linked PDF and, for derivatives, the XML tables)
  limit=None -> every edition of both publications (resumable: existing files skipped)
"""

import re
import socket
from pathlib import Path

from ofd import http

BASE = "https://www.occ.gov"
PUB = "/publications-and-resources/publications/"
STREAMS = {
    "derivatives": (
        PUB
        + "quarterly-report-on-bank-trading-and-derivatives-activities/index-quarterly-report-on-bank-trading-and-derivatives-activities.html",
        r'href="(%squarterly-report-on-bank-trading-and-derivatives-activities/files/q\d-\d{4}-derivatives-quarterly\.html)"' % PUB,
    ),
    "risk-perspective": (
        PUB + "semiannual-risk-perspective/index-semiannual-risk-perspective.html",
        r'href="(%ssemiannual-risk-perspective/files/semiannual-risk-perspective-(?:spring|fall)-\d{4}\.html)"' % PUB,
    ),
}
ATTACH = re.compile(
    r'href="(%s(?:quarterly-report-on-bank-trading-and-derivatives-activities|semiannual-risk-perspective)/files/[^"]+\.(?:pdf|xml))"' % PUB
)


def _prefer_ipv4():
    """occ.gov publishes an unreachable AAAA record on some networks; try IPv4 first (IPv6 remains a fallback)."""
    real = socket.getaddrinfo

    def getaddrinfo(*a, **kw):
        return sorted(real(*a, **kw), key=lambda r: r[0] != socket.AF_INET)

    socket.getaddrinfo = getaddrinfo


def _key(path):
    m = re.search(r"q(\d)-(\d{4})", path)
    if m:
        return (int(m.group(2)), int(m.group(1)))
    m = re.search(r"(spring|fall)-(\d{4})", path)
    return (int(m.group(2)), 1 if m.group(1) == "spring" else 2)


def fetch(out_dir, limit=None):
    _prefer_ipv4()
    out_dir = Path(out_dir)
    files, n = [], 0
    for name, (index, pattern) in STREAMS.items():
        d = out_dir / name
        d.mkdir(parents=True, exist_ok=True)
        pages = sorted(set(re.findall(pattern, http.get_text(BASE + index))), key=_key, reverse=True)
        if limit is not None:
            pages = pages[: int(limit)]
        for p in pages:
            dest = d / Path(p).name
            if not dest.exists():
                dest.write_text(http.get_text(BASE + p), encoding="utf-8")
            files.append(str(dest))
            n += 1
            for a in sorted(set(ATTACH.findall(dest.read_text(encoding="utf-8")))):
                adest = d / Path(a).name
                if not adest.exists():
                    try:
                        http.download(BASE + a, adest)
                    except http.FetchError as e:
                        if e.status in (403, 404):
                            continue
                        raise
                files.append(str(adest))
    return {"files": files, "records": n, "notes": "%d edition pages (plus pdf/xml attachments for derivatives)" % n}
