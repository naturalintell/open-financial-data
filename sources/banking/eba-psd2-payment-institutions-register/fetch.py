"""Fetch eba-psd2-payment-institutions-register: the EBA Register of payment and electronic money institutions under PSD2.

The EUCLID register publishes a nightly "golden copy" zip (one ~220 MB JSON file) listing every authorised
payment institution, e-money institution, account information service provider, exempt institution, their
agents, branches and passported services, as notified by the national competent authorities.

  filemetadata.json        pointer to the latest golden copy (path, size, sha256, timestamp)
  psd2-register.zip        full run: the whole golden copy zip (about 20 MB)
  psd2-register-head.json  sample mode: the first limit*100 kB of the JSON member, read through HTTP Range

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N*100 kB of the JSON member (cut mid-record; for inspection only)
  limit=None -> the complete golden copy zip
"""

import json
from pathlib import Path

from ofd import http

META = "https://euclid.eba.europa.eu/register/api/filemetadata"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = http.get_json(META)
    (out_dir / "filemetadata.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    url = meta["golden_copy_path_context"] + meta["latest_version_relative_zip_path"]
    files = [str(out_dir / "filemetadata.json")]
    if limit is None:
        dest = out_dir / "psd2-register.zip"
        if not dest.exists():
            http.download(url, dest, timeout=600)
        files.append(str(dest))
        records = 0
        notes = "golden copy %s, %s bytes" % (meta["latest_version_relative_zip_path"], meta["latest_version_relative_zip_size"])
    else:
        z = http.open_remote_zip(url)
        name = [n for n in z.namelist() if n.endswith(".json")][0]
        with z.open(name) as fh:
            head = fh.read(limit * 100000)
        dest = out_dir / "psd2-register-head.json"
        dest.write_bytes(head)
        files.append(str(dest))
        records = head.count(b'"ENT_NAT_REF_COD"')
        notes = "first %d bytes of %s (truncated)" % (len(head), name)
    return {"files": files, "records": records, "notes": notes}
