"""Fetch eu-transparency-register: the EU Transparency Register of interest representatives (lobbyists).

The register's official open-data export: one XML file with every registered organisation (identification number,
legal form, head and EU offices, goals and remit, fields of interest, EU initiatives followed, number of lobbyists and
FTEs, Parliament passes, financial data: lobbying costs, grants received, procurement), refreshed daily.
  https://transparency-register.europa.eu/odplastorganisationxml_en  ->  .../public/files/ODP/download/XML/latest

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N MiB of the XML (HTTP Range), cut at a record boundary
  limit=None -> the whole file (about 120 MB, resumable)
"""

from pathlib import Path

from ofd import http

URL = "https://transparency-register.europa.eu/odplastorganisationxml_en"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / "transparency-register-latest.xml"
    if limit is None:
        if not dest.exists():
            http.download(URL, dest, timeout=300)
    else:
        raw = http.get(URL, max_bytes=limit * 1024 * 1024, timeout=120).content
        end = raw.rfind(b"</ns2:interestRepresentative>")
        end = raw.rfind(b"</interestRepresentative>") if end < 0 else end
        if end > 0:  # cut at a record boundary
            tag = b"</ns2:interestRepresentative>" if b"</ns2:interestRepresentative>" in raw else b"</interestRepresentative>"
            raw = raw[: end + len(tag)] + b"\n"
        dest.write_bytes(raw)
    text = dest.read_bytes()
    n = text.count(b"<interestRepresentative>") + text.count(b"<ns2:interestRepresentative>")
    return {"files": [str(dest)], "records": n, "notes": "limit = MiB of XML in sample mode"}
