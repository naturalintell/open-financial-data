"""Fetch localview-public-meeting-transcripts: LocalView v3, transcripts of US local government meetings.

LocalView (Barari & Simko, Harvard Dataverse doi:10.7910/DVN/NJTBEM, CC0) is the product of a construction recipe that this
directory reuses: find the YouTube channels of town and city councils, planning commissions and school boards, pull every
video's YouTube auto-caption (speech to text done by YouTube), match each channel to a Census place. The result is shipped as
three tar files of gzipped caption texts (one file per meeting, named <channel_id>__<video_id>.txt.gz) plus one parquet of
metadata (title, date, place FIPS, government type).

fetch(out_dir, limit=None)
  limit=N    -> reads the first ~N transcripts of part 1 with an HTTP Range request (about 15 KB compressed each), writes
                each as plain text under transcripts/, skips the "<No transcript available>" and "<No caption available>" stubs, and also saves the
                codebook.
  limit=None -> downloads the metadata parquet, the codebook and the three tar parts as they are (5.5 GB, resumable).
"""

import gzip
import io
import tarfile
from pathlib import Path

from ofd import http

ACCESS = "https://dataverse.harvard.edu/api/access/datafile/%d"
FILES = {
    "codebook.md": 14077924,
    "meta_localview.parquet": 14522723,
    "transcripts_localview_part1.tar": 14522725,
    "transcripts_localview_part2.tar": 14522726,
    "transcripts_localview_part3.tar": 14522727,
}
BYTES_PER_TRANSCRIPT = 40000  # header + gz transcript + stubs (the first channel in part 1 is 76 percent stubs)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    if limit is None:
        for name, fid in FILES.items():
            dest = out_dir / name
            if not dest.exists():
                http.download(ACCESS % fid, dest)
            files.append(str(dest))
        return {"files": files, "records": 0, "notes": "full tars and metadata saved as is; unpack with tar xf, gunzip each member"}
    cb = out_dir / "codebook.md"
    cb.write_bytes(http.get(ACCESS % FILES["codebook.md"]).content)
    files.append(str(cb))
    nbytes = max(200_000, int(limit) * BYTES_PER_TRANSCRIPT)
    blob = http.get(ACCESS % FILES["transcripts_localview_part1.tar"], headers={"Range": "bytes=0-%d" % (nbytes - 1)}).content
    tdir = out_dir / "transcripts"
    tdir.mkdir(exist_ok=True)
    n = stubs = 0
    tf = tarfile.open(fileobj=io.BytesIO(blob))
    try:
        for m in tf:
            if not m.isfile():
                continue
            try:
                text = gzip.decompress(tf.extractfile(m).read()).decode("utf-8", errors="replace")
            except Exception:
                break  # the range cut this member
            if text.lstrip().startswith("<No ") and len(text) < 100:  # "<No transcript available>" / "<No caption available>"
                stubs += 1
                continue
            dest = tdir / (m.name.replace("/", "_").replace(".txt.gz", ".txt"))
            dest.write_text(text, encoding="utf-8")
            files.append(str(dest))
            n += 1
            if n >= limit:
                break
    except tarfile.ReadError:
        pass
    return {"files": files[:25], "records": n, "notes": "%d transcripts written, %d empty stubs skipped" % (n, stubs)}
