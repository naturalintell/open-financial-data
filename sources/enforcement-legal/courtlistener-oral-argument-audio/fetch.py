"""Fetch courtlistener-oral-argument-audio: federal appellate oral-argument recordings and their transcripts.

CourtListener (Free Law Project) hosts about 59,500 hours of oral-argument audio from the federal circuit courts and
generates a speech-to-text transcript for nearly every recording. The transcripts are NOT behind the API token: Free
Law Project publishes the whole `audio_audio` table (one row per recording, transcript column `stt_transcript`) as a
monthly keyless bulk file on its public S3 bucket:

  https://com-courtlistener-storage.s3-us-west-2.amazonaws.com/bulk-data/oral-arguments-<YYYY-MM-DD>.csv.bz2   (~690 MB)

The bulk files carry a Public Domain Mark ("free of known copyright restrictions", CourtListener bulk-data page).
The REST API (/api/rest/v4/audio/) needs a token and is not used.

Per run the fetcher writes audio.jsonl, one JSON line per non-blocked recording:
  id, case_name, case_name_full, judges, date_argued (from the mp3 path), duration (seconds), court_source (code),
  download_url (court original), mp3 (CourtListener path), docket_id (join key to the dockets bulk file),
  stt_status, stt_source, stt_transcript
The mp3 files are never downloaded.

fetch(out_dir, limit=None)
  limit=N    -> the first N recordings of the bulk file (reads only the first few MB through a Range request)
  limit=None -> the whole bulk file (about 690 MB, resumable download kept in out_dir), decoded in a stream
"""

import bz2
import codecs
import csv
import json
import re
from pathlib import Path

from ofd import http

BUCKET = "https://com-courtlistener-storage.s3-us-west-2.amazonaws.com/"
DATE_IN_PATH = re.compile(r"mp3/(\d{4})/(\d{2})/(\d{2})/")
BYTES_PER_ROW = 12_000  # compressed bytes read per requested row in sample mode (measured about 7,000; margin for long rows)


def _latest_key():
    xml = http.get_text(BUCKET, params={"prefix": "bulk-data/oral-arguments-"})
    keys = re.findall(r"<Key>(bulk-data/oral-arguments-\d{4}-\d{2}-\d{2}\.csv\.bz2)</Key>", xml)
    if not keys:
        raise http.FetchError("no oral-arguments bulk file found in the CourtListener bucket", None, BUCKET)
    return sorted(keys)[-1]


def _lines(chunks):
    """Decode bz2 chunks to text lines (keeping line ends so csv can span multi-line fields)."""
    dec = bz2.BZ2Decompressor()
    text = codecs.getincrementaldecoder("utf-8")(errors="replace")
    tail = ""
    for chunk in chunks:
        while chunk:
            if dec.eof:
                dec = bz2.BZ2Decompressor()  # concatenated streams
            try:
                out = dec.decompress(chunk)
            except (OSError, EOFError, ValueError):
                return
            chunk = dec.unused_data if dec.eof else b""
            buf = tail + text.decode(out)
            parts = buf.splitlines(True)
            tail = ""
            if parts and not parts[-1].endswith(("\n", "\r")):
                tail = parts.pop()
            for p in parts:
                yield p
    if tail:
        yield tail


def _file_chunks(path, size=1 << 20):
    with open(path, "rb") as fh:
        while True:
            b = fh.read(size)
            if not b:
                break
            yield b


def _rows(chunks, drop_last):
    csv.field_size_limit(1 << 30)
    reader = csv.reader(_lines(chunks))
    hdr = next(reader)
    prev = None
    for row in reader:
        if len(row) != len(hdr):
            continue
        if prev is not None:
            yield prev
        prev = dict(zip(hdr, row))
    if prev is not None and not drop_last:
        yield prev


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    key = _latest_key()
    url = BUCKET + key
    if limit is None:
        bz = out_dir / key.rsplit("/", 1)[-1]
        if not bz.exists():
            http.download(url, bz)
        chunks, truncated = _file_chunks(bz), False
    else:
        want = max(1_000_000, int(limit) * BYTES_PER_ROW)
        r = http.get(url, max_bytes=want)
        chunks, truncated = [r.content], r.truncated
    out = out_dir / "audio.jsonl"
    n = with_text = skipped = 0
    hours = 0.0
    with open(out, "w", encoding="utf-8") as fh:
        for d in _rows(chunks, drop_last=truncated):
            if d.get("blocked") == "t":
                skipped += 1
                continue
            m = DATE_IN_PATH.search(d.get("local_path_mp3", ""))
            dur = int(d["duration"]) if (d.get("duration") or "").isdigit() else None
            rec = {
                "id": int(d["id"]),
                "case_name": d["case_name"],
                "case_name_full": d["case_name_full"],
                "judges": d["judges"],
                "date_argued": "-".join(m.groups()) if m else None,
                "duration": dur,
                "court_source": d["source"],
                "download_url": d["download_url"],
                "mp3": d["local_path_mp3"],
                "docket_id": int(d["docket_id"]) if (d.get("docket_id") or "").isdigit() else None,
                "stt_status": d["stt_status"],
                "stt_source": d["stt_source"],
                "stt_transcript": d["stt_transcript"],
            }
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
            if rec["stt_transcript"]:
                with_text += 1
                hours += (dur or 0) / 3600.0
            if limit is not None and n >= limit:
                break
    return {
        "files": [str(out)],
        "records": n,
        "notes": "%s: %d recordings (%d blocked skipped), %d with stt_transcript, %.0f audio hours with text"
        % (key, n, skipped, with_text, hours),
    }
