"""Fetch openstates-people: Open States "people" repo, YAML records for US state legislators, governors, some mayors and committees.

Source: https://github.com/openstates/people (CC0). Layout: data/<state>/{legislature,executive,municipalities,retired,committees}/*.yml;
each person file carries name, party, roles with district/chamber/dates, contact info, and external ids (openstates, plus ids
that link to other datasets). The data/us directory mirrors unitedstates/congress-legislators in the Open States schema.

fetch(out_dir, limit=None)
  limit=N    -> stream the first ~3 MB of the repository tarball and keep the first N YAML files that are complete
  limit=None -> download the whole tarball from codeload.github.com (resumable) and keep it as-is
"""

import io
import tarfile
from pathlib import Path

from ofd import http

TARBALL = "https://codeload.github.com/openstates/people/tar.gz/refs/heads/main"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is None:
        dest = out_dir / "openstates-people-main.tar.gz"
        http.download(TARBALL, dest, timeout=600)
        with tarfile.open(dest, "r:gz") as tf:
            n = sum(1 for m in tf if m.isfile() and m.name.endswith((".yml", ".yaml")))
        return {"files": [str(dest)], "records": n, "notes": "%d YAML files in the tarball" % n}
    resp = http.get(TARBALL, max_bytes=3_000_000, timeout=300)
    n, files = 0, []
    try:
        with tarfile.open(fileobj=io.BytesIO(resp.content), mode="r|gz") as tf:
            for m in tf:
                if not (m.isfile() and m.name.endswith((".yml", ".yaml")) and "/data/" in "/" + m.name):
                    continue
                data = tf.extractfile(m).read()
                if len(data) != m.size:
                    break
                rel = Path(m.name.split("/", 1)[1])
                dest = out_dir / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
                files.append(str(dest))
                n += 1
                if n >= limit:
                    break
    except (EOFError, tarfile.ReadError, OSError):
        pass  # the byte-range cut ends mid-archive by design
    return {"files": files[:20], "records": n, "notes": "%d YAML files from the head of the tarball" % n}
