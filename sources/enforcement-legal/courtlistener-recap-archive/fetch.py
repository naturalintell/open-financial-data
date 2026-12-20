"""Fetch courtlistener-recap-archive: the RECAP Archive of PACER documents (public S3 objects, Free Law Project).

Keys: recap/gov.uscourts.<court>.<pacer_case_id>.<doc_number>.<attachment>.pdf  (document PDFs)
      recap/gov.uscourts.<court>.<pacer_case_id>.docket.xml                      (docket sheet with all entries)
The bucket com-courtlistener-storage allows anonymous listing and GET. About 236 court prefixes (district,
bankruptcy and appellate courts).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N objects (docket XML and PDFs) of the first court prefixes with a stratified
                mix: ~1/3 docket XML, ~2/3 PDFs under 3 MB, from the 'nysb' (SDNY bankruptcy) prefix
  limit=None -> list every court prefix and download all objects (resumable: existing files skipped).
                This is multi-terabyte; set COURTS to restrict to some courts, and DOCKETS_ONLY for just docket XML.
"""

import re
import urllib.parse
from pathlib import Path

from ofd import http

BUCKET = "https://com-courtlistener-storage.s3-us-west-2.amazonaws.com/"
SAMPLE_COURT = "nysb"
COURTS = None  # e.g. ["nysb", "nysd", "deb"] to restrict a full run
DOCKETS_ONLY = False


def courts():
    t = http.get_text(BUCKET, params={"prefix": "recap/gov.uscourts.", "delimiter": ".", "max-keys": 1000})
    out = []
    for p in re.findall(r"<Prefix>(.*?)</Prefix>", t):
        m = re.match(r"recap/gov\.uscourts\.([a-z0-9]+)\.$", p)
        if m:
            out.append(m.group(1))
    return out


def list_court(court, maxkeys=None):
    """Yield (key, size) for one court prefix."""
    marker, n = "", 0
    while True:
        t = http.get_text(BUCKET, params={"prefix": "recap/gov.uscourts.%s." % court, "marker": marker, "max-keys": 1000})
        got = re.findall(r"<Key>(.*?)</Key>.*?<Size>(\d+)</Size>", t)
        for k, s in got:
            yield k, int(s)
            n += 1
            if maxkeys and n >= maxkeys:
                return
        if "<IsTruncated>true" in t and got:
            marker = got[-1][0]
        else:
            return


def _get(key, out_dir):
    dest = out_dir / key
    if not dest.exists():
        http.download(BUCKET + urllib.parse.quote(key, safe="/"), dest, timeout=300)
    return str(dest)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, n_docket, n_pdf = [], 0, 0
    if limit is not None:
        for key, size in list_court(SAMPLE_COURT, maxkeys=400):
            if key.endswith(".docket.xml") and n_docket < max(1, limit // 3):
                files.append(_get(key, out_dir))
                n_docket += 1
            elif key.endswith(".pdf") and 0 < size < 3_000_000 and n_pdf < limit - max(1, limit // 3):
                files.append(_get(key, out_dir))
                n_pdf += 1
            if n_docket + n_pdf >= limit:
                break
        return {
            "files": files,
            "records": n_docket + n_pdf,
            "notes": "%d docket XML + %d PDFs from court %s" % (n_docket, n_pdf, SAMPLE_COURT),
        }
    n, sample = 0, []
    for court in COURTS or courts():
        for key, size in list_court(court):
            if DOCKETS_ONLY and not key.endswith(".docket.xml"):
                continue
            if key.endswith((".pdf", ".xml")):
                path = _get(key, out_dir)
                n += 1
                if len(sample) < 50:
                    sample.append(path)
    return {"files": sample, "records": n, "notes": "%d objects" % n}
