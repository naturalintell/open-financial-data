"""Fetch france-legifrance-legi: LEGI, the French consolidated legislation database (DILA open data / Legifrance).

The DILA index at https://echanges.dila.gouv.fr/OPENDATA/LEGI/ holds one full "Freemium_legi_global_<stamp>.tar.gz"
(about 1.2 GB compressed) plus daily incremental LEGI_<stamp>.tar.gz files. The tar holds one XML per
article (LEGIARTI), section (LEGISCTA) and text version (LEGITEXT): codes (Code monetaire et financier,
Code de commerce...), laws, decrees and orders, in force and historic versions.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: read the first ~1.5 MB of the full archive through an HTTP Range request,
                decompress the stream and extract up to N XML members (default 200)
  limit=None -> download the whole Freemium archive to out_dir/Freemium_legi_global_*.tar.gz (resumable via
                .part files) and every daily increment published after it. Extraction is left to the
                collection run: `tar xzf` the archive, then apply the increments in date order.
"""

import re
import tarfile
import zlib
from io import BytesIO
from pathlib import Path

from ofd import http

BASE = "https://echanges.dila.gouv.fr/OPENDATA/LEGI/"


def _listing():
    html = http.get_text(BASE)
    full = sorted(set(re.findall(r'href="(Freemium_legi_global_[0-9\-]+\.tar\.gz)"', html)))
    incr = sorted(set(re.findall(r'href="(LEGI_[0-9\-]+\.tar\.gz)"', html)))
    if not full:
        raise RuntimeError("no Freemium_legi_global archive found at %s" % BASE)
    return full[-1], incr


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    full, incr = _listing()
    if limit:
        raw = http.get(BASE + full, max_bytes=1_500_000).content
        stream = zlib.decompressobj(31).decompress(raw)
        tf = tarfile.open(fileobj=BytesIO(stream), mode="r|")
        files, n = [], 0
        try:
            for m in tf:
                if not m.isfile() or not m.name.endswith(".xml"):
                    continue
                dest = out_dir / m.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(tf.extractfile(m).read())
                files.append(str(dest))
                n += 1
                if n >= limit:
                    break
        except (tarfile.ReadError, EOFError, zlib.error):
            pass  # the range cut the stream mid-member; everything before it is complete
        return {"files": files[:20], "records": n, "notes": "sample from %s: %d XML members" % (full, n)}
    files = []
    stamp = re.search(r"global_([0-9]{8}-[0-9]{6})", full).group(1)
    for name in [full] + [i for i in incr if re.search(r"LEGI_([0-9]{8}-[0-9]{6})", i).group(1) > stamp]:
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + name, dest, timeout=300)
        files.append(str(dest))
    return {"files": files[:20], "records": len(files), "notes": "archive + %d increments (not extracted)" % (len(files) - 1)}
