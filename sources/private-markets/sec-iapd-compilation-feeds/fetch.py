"""Fetch sec-iapd-compilation-feeds: SEC IAPD "Compilation Reports", the daily bulk XML of every investment adviser firm and every individual investment adviser representative.

Listed in https://reports.adviserinfo.sec.gov/reports/CompilationReports/CompilationReports.manifest.json (keyless; the manifest names the
current files, which are re-issued daily under a dated name):
  IA_INDVL_Feed_MM_DD_YYYY.xml.zip       individuals: CRD number, name, current and prior employments (firm CRD, office, dates),
                                          registrations by state/SRO, exams passed, disclosure counts and disclosure events
  IA_FIRM_SEC_Feed_MM_DD_YYYY.xml.gz     SEC-registered adviser firms: Form ADV items, regulatory AUM, owners/officers, disclosures
  IA_FIRM_STATE_Feed_MM_DD_YYYY.xml.gz   state-registered adviser firms
Join keys: individual CRD (IndvlPK/@indvlPK), firm CRD (@firmCRDNb), SEC number (801-...).

fetch(out_dir, limit=None)
  limit=N    -> about N records of each feed, cut from the head of the remote file (Range requests) on a record boundary
  limit=None -> the three current files downloaded whole (resumable); run daily for history snapshots
"""

import re
import zlib
from pathlib import Path

from ofd import http

BASE = "https://reports.adviserinfo.sec.gov/reports/CompilationReports/"
MANIFEST = BASE + "CompilationReports.manifest.json"
HEAD_BYTES = 6_000_000  # sample cut; large enough for several hundred records
RECORD = {"IA_INDVL_Feed": b"</Indvl>", "IA_FIRM_SEC_Feed": b"</Firm>", "IA_FIRM_STATE_Feed": b"</Firm>"}


def _trim(xml, closer, limit):
    """Keep the XML prolog plus the first `limit` complete records, and close the document."""
    end, n = 0, 0
    pos = 0
    while n < limit:
        i = xml.find(closer, pos)
        if i < 0:
            break
        pos = end = i + len(closer)
        n += 1
    head = xml[:end]
    return head + b"\n<!-- sample cut: remaining records omitted -->\n", n


def _head_of_zip(url, nbytes):
    zf = http.open_remote_zip(url)
    member = zf.namelist()[0]
    with zf.open(member) as fh:
        return fh.read(nbytes), member


def _head_of_gz(url, nbytes):
    raw = http.get(url, max_bytes=nbytes // 4, timeout=300).content
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    return d.decompress(raw), url.rsplit("/", 1)[1][:-3]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = http.get_json(MANIFEST)
    files, total = [], 0
    for f in manifest.get("files", []):
        name = f["name"]
        prefix = re.sub(r"_\d\d_\d\d_\d{4}.*$", "", name)
        if prefix not in RECORD:
            continue
        url = BASE + name
        if limit is None:
            dest = out_dir / name
            if not dest.exists():
                http.download(url, dest, timeout=900)
            files.append(str(dest))
            continue
        data, member = _head_of_zip(url, HEAD_BYTES) if name.endswith(".zip") else _head_of_gz(url, HEAD_BYTES)
        cut, n = _trim(data, RECORD[prefix], limit)
        dest = out_dir / (prefix + ".sample.xml")
        dest.write_bytes(cut)
        files.append(str(dest))
        total += n
    return {"files": files, "records": total, "notes": "manifest date %s" % (manifest.get("files") or [{}])[0].get("date")}
