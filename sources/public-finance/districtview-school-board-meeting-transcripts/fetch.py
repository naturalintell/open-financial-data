"""Fetch districtview-school-board-meeting-transcripts: DistrictView (Simko, Johnson, Holman, Reece), YouTube captions of US school board meetings.

Harvard Dataverse doi:10.7910/DVN/ERDATA (CC0, no login for the public files):
  codebook.md, meta_districtview.parquet (19 MB), transcripts_districtview_part{1,2,3,4}.tar (6.6 GB of <channel_id>__<video_id>.txt.gz).
Direct file URL: https://dataverse.harvard.edu/api/access/datafile/<fileId>  (supports Range; file ids are looked up from the dataset API).

fetch(out_dir, limit=None)
  limit=N    -> sample: read the first ~6 MB of part 1 of the tar through an HTTP Range request, gunzip the first N
                non-empty transcripts and write them as transcripts/<channel>__<video>.txt, plus the codebook.
  limit=None -> download the codebook, the metadata parquet and the four tar files (resumable). Parquet needs a
                third-party reader (pyarrow); we save the raw file.
"""

import gzip
from pathlib import Path

from ofd import http

DOI = "doi:10.7910/DVN/ERDATA"
API = "https://dataverse.harvard.edu/api/datasets/:persistentId/versions/:latest/files"
ACCESS = "https://dataverse.harvard.edu/api/access/datafile/%d"
SAMPLE_BYTES = 6_000_000


def _files():
    d = http.get_json(API + "?persistentId=" + DOI)  # colon and slash must stay unescaped (the WAF 403s on %3A)
    return {f["dataFile"]["filename"]: f["dataFile"] for f in d["data"]}


def _iter_tar(blob):
    """Yield (name, bytes) members of a (possibly truncated) tar held in memory."""
    i = 0
    while i + 512 <= len(blob):
        hdr = blob[i : i + 512]
        if hdr[257:262] != b"ustar":
            return
        name = hdr[:100].split(b"\0")[0].decode("utf8", "ignore")
        size = int(hdr[124:135].decode().strip("\0 ") or "0", 8)
        data = blob[i + 512 : i + 512 + size]
        if len(data) < size:
            return
        yield name, data
        i += 512 + ((size + 511) // 512) * 512


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = _files()
    written = []
    cb = files["codebook.md"]
    written.append(http.download(ACCESS % cb["id"], out_dir / "codebook.md")["path"])
    part1 = files["transcripts_districtview_part1.tar"]
    if limit is not None:
        blob = http.get(ACCESS % part1["id"], headers={"Range": "bytes=0-%d" % (SAMPLE_BYTES - 1)}, timeout=180).content
        tdir = out_dir / "transcripts"
        tdir.mkdir(exist_ok=True)
        n = empty = 0
        for name, data in _iter_tar(blob):
            if len(data) < 200:
                empty += 1
                continue
            text = gzip.decompress(data).decode("utf8", "ignore")
            (tdir / name.replace(".gz", "")).write_text(text, encoding="utf-8")
            n += 1
            if n >= limit:
                break
        return {
            "files": written,
            "records": n,
            "notes": "%d non-empty transcripts (skipped %d empty 'No transcript' stubs) from the first 6 MB of part 1" % (n, empty),
        }
    for fn in (
        "meta_districtview.parquet",
        "transcripts_districtview_part1.tar",
        "transcripts_districtview_part2.tar",
        "transcripts_districtview_part3.tar",
        "transcripts_districtview_part4.tar",
    ):
        dest = out_dir / fn
        if dest.exists():
            written.append(str(dest))
            continue
        written.append(http.download(ACCESS % files[fn]["id"], dest, timeout=600)["path"])
    return {"files": written, "records": None, "notes": "full tar files downloaded; unpack with tar, gunzip each member"}
