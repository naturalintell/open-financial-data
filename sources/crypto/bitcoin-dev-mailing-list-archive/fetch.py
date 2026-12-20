"""Fetch bitcoin-dev-mailing-list-archive: the bitcoindev@googlegroups.com mailing list (successor to bitcoin-dev) via public-inbox.

gnusha.org runs a public-inbox mirror (https://gnusha.org/pi/bitcoindev/) and invites anyone to clone or mirror it
(see its /_/text/mirror/ page). The whole archive is available as one gzip-compressed mbox stream,
https://gnusha.org/pi/bitcoindev/all.mbox.gz. This is where soft-fork proposals, BIP drafts, consensus-cleanup and
mempool-policy debates happen before they become BIPs. The fetcher saves the raw mbox.gz and writes messages.jsonl
(message-id, in-reply-to, date, from-name, subject, body text with quoted-reply lines removed) parsed with the standard-library email package.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: read only the first ~1.5 MB of the compressed stream and keep the first N messages
  limit=None -> the complete mbox.gz and every message parsed (resumable only by re-downloading: the endpoint is a dynamic stream)
"""

import email
import email.policy
import email.utils
import json
import re
import zlib
from pathlib import Path

from ofd import http

URL = "https://gnusha.org/pi/bitcoindev/all.mbox.gz"
SAMPLE_BYTES = 1536 * 1024
FROM_LINE = re.compile(rb"^From [^\s]+ +\w{3} \w{3} +\d+ \d\d:\d\d:\d\d \d{4}\s*$")


def iter_messages(gz_path):
    """Yield raw message bytes from a (possibly truncated) gzip mbox, splitting on 'From ' separator lines."""
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    buf, cur = b"", []
    with open(gz_path, "rb") as fh:
        while True:
            chunk = fh.read(1 << 20)
            if not chunk:
                break
            try:
                buf += d.decompress(chunk)
            except zlib.error:
                break
            *lines, buf = buf.split(b"\n")
            for line in lines:
                if FROM_LINE.match(line) and cur:
                    yield b"\n".join(cur)
                    cur = []
                elif not FROM_LINE.match(line):
                    cur.append(line)
    # the last (possibly truncated) message is dropped in sample mode, kept when the stream ended cleanly
    if cur and d.eof:
        yield b"\n".join(cur + [buf])


def parse(raw):
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    body = msg.get_body(preferencelist=("plain",))
    try:
        text = body.get_content() if body is not None else ""
    except Exception:  # undecodable charset
        text = ""
    lines = text.split("\n")
    kept = [l for l in lines if not l.lstrip().startswith(">")]  # quoted reply text duplicates earlier messages
    text = "\n".join(kept)
    name, _addr = email.utils.parseaddr(str(msg.get("From", "")))
    return {
        "message_id": str(msg.get("Message-ID", "")).strip("<> "),
        "in_reply_to": str(msg.get("In-Reply-To", "")).strip("<> "),
        "date": str(msg.get("Date", "")),
        "from_name": name,
        "subject": str(msg.get("Subject", "")),
        "quoted_lines_removed": len(lines) - len(kept),
        "body": text,
    }


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    gz = out_dir / "bitcoindev_all.mbox.gz"
    http.download(URL, gz, max_bytes=SAMPLE_BYTES if limit is not None else None, resume=False, timeout=600)
    n = 0
    with open(out_dir / "messages.jsonl", "w", encoding="utf-8") as out:
        for raw in iter_messages(gz):
            out.write(json.dumps(parse(raw), ensure_ascii=False) + "\n")
            n += 1
            if limit is not None and n >= limit:
                break
    return {
        "files": [str(gz), str(out_dir / "messages.jsonl")],
        "records": n,
        "notes": "%d messages parsed; mbox.gz %.1f MB" % (n, gz.stat().st_size / 1e6),
    }
