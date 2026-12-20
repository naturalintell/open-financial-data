"""Fetch peru-sunat-ruc-padron-reducido: SUNAT (Peruvian tax authority) "Padron Reducido RUC",
the public daily-refreshed register of every taxpayer RUC (companies and individuals): RUC number,
name or razon social, status (activo / baja), domicile condition (habido / no habido) and address
fields (ubigeo, via, zona, numero, departamento ...).

One keyless zip (~396 MB, pipe-separated latin-1 text, member padron_reducido_ruc.txt). The server
honours HTTP Range, so sample mode inflates just the first few hundred KB.

fetch(out_dir, limit=None)
  limit=N    -> first ~N lines of the text file (zip prefix inflated with zlib)
  limit=None -> the whole zip (resumable via the .part file)
"""

import struct
import zlib
from pathlib import Path

from ofd import http

URL = "http://www2.sunat.gob.pe/padron_reducido_ruc.zip"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "padron_reducido_ruc.zip"
        if not dest.exists():
            http.download(URL, dest)
        return {"files": [str(dest)], "records": None, "notes": "full zip"}
    raw = http.get(URL, max_bytes=max(16384, limit * 40)).content
    nlen, elen = struct.unpack("<HH", raw[26:30])
    data = zlib.decompressobj(-zlib.MAX_WBITS).decompress(raw[30 + nlen + elen :])
    lines = data.decode("latin-1").splitlines()[: limit + 1]
    dest = out_dir / "padron_reducido_ruc.sample.txt"
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"files": [str(dest)], "records": len(lines) - 1, "notes": "first rows of padron_reducido_ruc.txt"}
