"""Fetch fema-nfip-claims-policies: OpenFEMA redacted NFIP claims (v3) and policies (v3).

Official bulk CSV files from OpenFEMA (one file per dataset, refreshed monthly):
  claims.csv     ~2.7M claims since 1978
  policies.csv   ~75M policy records since 2009 (a ~40 GB file)
The paged API (https://www.fema.gov/api/open/v3/NfipPolicies?$top=10000&$skip=N) is the fallback if the
bulk files move.

fetch(out_dir, limit=None)
  limit=N    -> sample: first ~N records of each file (byte-range of the same bulk CSV, cut at a whole line)
  limit=None -> both full files, resumable via .part files
"""

from pathlib import Path

from ofd import http

BASE = "https://www.fema.gov/about/reports-and-data/openfema/v3/"
FILES = {"claims.csv": "NfipClaimsV3.csv", "policies.csv": "NfipPoliciesV3.csv"}
BYTES_PER_ROW = 420  # rows run about 400 bytes each


def _trim_to_lines(path):
    """Cut a byte-limited CSV at its last complete line; return the number of data rows."""
    data = path.read_bytes()
    cut = data.rfind(b"\n")
    if cut > 0:
        data = data[: cut + 1]
    path.write_bytes(data)
    return max(data.count(b"\n") - 1, 0)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    for name, remote in FILES.items():
        dest = out_dir / name
        if limit is None:
            if not dest.exists():
                http.download(BASE + remote, dest, timeout=300)
            rows = None
        else:
            http.download(BASE + remote, dest, max_bytes=limit * BYTES_PER_ROW + 4096, resume=False)
            rows = _trim_to_lines(dest)
            records += rows
        files.append(str(dest))
        notes.append("%s: %s rows" % (name, rows if rows is not None else "full file"))
    return {"files": files, "records": records, "notes": "; ".join(notes)}
