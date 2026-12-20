"""The KL3M pre-tokenized corpora (ALEA Institute) on the Hugging Face Hub.

    from ofd.kit import kl3m

    def fetch(out_dir, limit=None):
        return kl3m.fetch(out_dir, limit, REPOS)

The ``alea-institute/kl3m-data-*`` repos hold Parquet shards of rows ``identifier`` (the original ``s3://data.kl3m.ai/...``
key), ``dataset``, ``mime_type`` and ``tokens``: the document text already tokenized with the open ``kl3m-004-128k-cased``
byte-level BPE tokenizer. The text is not stored; ``Decoder`` turns token ids back into text.

* Sample mode reads a few rows of random shards straight from the CDN with Range requests (``ofd.kit.parquet``), falling
  back to the dataset viewer's ``/rows`` when a shard cannot be read.
* A full run downloads every shard and the tokenizer.

The decoder is pure (unit-tested); the rest goes through ``ofd.http``. Nothing runs at import time.
"""

from __future__ import annotations

import json
import random
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .. import http
from . import huggingface, parquet

TOKENIZER_URL = "https://huggingface.co/alea-institute/kl3m-004-128k-cased/resolve/main/tokenizer.json"
TOKENIZER_FILE = "kl3m-004-128k-cased.tokenizer.json"
MAX_SAMPLE_TOKENS = 6000  # tokens decoded per sampled document


def byte_decoder() -> Dict[str, int]:
    """GPT-2 style byte-level BPE alphabet: the printable character standing for each byte, mapped back to the byte."""
    bs = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return {chr(c): b for b, c in zip(bs, cs)}


class Decoder:
    """Decode ``kl3m-004-128k-cased`` token ids to text from the model's ``tokenizer.json`` (a byte-level BPE).

    The NFKC normaliser of the tokenizer is not reversible and is ignored, so text decodes up to normalisation.
    """

    def __init__(self, tokenizer: Any) -> None:
        """``tokenizer`` is the path of ``tokenizer.json`` or the already parsed dict."""
        if not isinstance(tokenizer, dict):
            with open(tokenizer, encoding="utf-8") as fh:
                tokenizer = json.load(fh)
        self.inv = {v: k for k, v in tokenizer["model"]["vocab"].items()}
        for a in tokenizer.get("added_tokens", []):
            self.inv[a["id"]] = a["content"]
        self.u2b = byte_decoder()

    def decode(self, ids: Sequence[int]) -> str:
        out = bytearray()
        for i in ids:
            for ch in self.inv.get(i, ""):  # whitespace runs are stored as literal characters, the rest as byte-level symbols
                b = self.u2b.get(ch)
                if b is None:
                    out += ch.encode("utf-8")
                else:
                    out.append(b)
        return out.decode("utf-8", "replace")


def sample_record(identifier: str, mime_type: Optional[str], token_ids: Sequence[int], dec: Decoder) -> Dict[str, Any]:
    """The JSON line written for one sampled row."""
    return {"identifier": identifier, "mime_type": mime_type, "n_tokens": len(token_ids), "text": dec.decode(token_ids[:MAX_SAMPLE_TOKENS])}


def _shards(repo: str) -> List[Dict[str, Any]]:
    """The Parquet files in the ``data/`` folder of a repo (one listing page)."""
    return [f for f in http.get_json(huggingface.tree_url(repo, "data")) if f.get("path", "").endswith(".parquet")]


def sample_via_parquet(repo: str, dec: Decoder, want_rows: int, out: Any, keep: Optional[str] = None) -> int:
    """Write up to ``want_rows`` decoded rows as JSON lines to ``out``: one random row group per random shard, by Range reads.

    ``keep`` skips rows whose identifier does not contain it. Returns the rows written.
    """
    tree = _shards(repo)
    rng = random.Random(7)
    n = 0
    for f in rng.sample(tree, len(tree)):
        if n >= want_rows:
            break
        get = parquet.range_reader(huggingface.resolve_url(repo, f["path"]))
        md = parquet.read_footer(get, f["size"])
        g = rng.randrange(len(md[4]))
        ids = [(x or b"").decode("utf-8", "replace") for x in parquet.read_column(get, md, g, "identifier")]
        mimes = [(x or b"").decode() for x in parquet.read_column(get, md, g, "mime_type")]
        toks = parquet.read_column(get, md, g, "tokens")
        for i, m, t in zip(ids, mimes, toks):
            if keep and keep not in i:
                continue
            out.write(json.dumps(sample_record(i, m, t, dec), ensure_ascii=False) + "\n")
            n += 1
            if n >= want_rows:
                break
    return n


def sample_via_rows_api(repo: str, dec: Decoder, want_rows: int, out: Any) -> int:
    """Write about ``want_rows`` decoded rows through the dataset viewer: pages of 5 rows spread over the dataset."""
    total = huggingface.total_rows(repo)
    n, per = 0, 5
    n_req = max(1, -(-want_rows // per))
    for i in range(n_req):
        d = http.get_json(
            huggingface.SERVER + "/rows",
            params={
                "dataset": repo,
                "config": "default",
                "split": "train",
                "offset": (total // n_req) * i,
                "length": min(per, want_rows - n),
            },
        )
        for r in d["rows"]:
            row = r["row"]
            out.write(json.dumps(sample_record(row["identifier"], row.get("mime_type"), row["tokens"], dec), ensure_ascii=False) + "\n")
            n += 1
    return n


def fetch(
    out_dir: Any, limit: Optional[int], repos: Sequence[str], keep: Optional[str] = None, needs_zstd: Sequence[str] = ()
) -> Dict[str, Any]:
    """The whole ``fetch()`` of a KL3M source.

    Sample mode writes ``sample.jsonl`` ``{identifier, mime_type, n_tokens, text}`` with about ``limit`` rows split over the
    repos; the tokenizer is kept in the system temp dir so it does not count as sample data. A full run downloads every
    Parquet shard of every repo (raw token ids, resumable) and the tokenizer. ``keep`` filters sampled identifiers; repos in
    ``needs_zstd`` (shards with ZSTD pages) go straight to the rows API when the ``zstd`` command is missing.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tok = (Path(tempfile.gettempdir()) / TOKENIZER_FILE) if limit is not None else (out_dir / TOKENIZER_FILE)
    if not tok.exists():
        http.download(TOKENIZER_URL, tok)
    if limit is not None:
        dec = Decoder(tok)
        dest = out_dir / "sample.jsonl"
        n = 0
        notes: List[str] = []
        per_repo = max(1, limit // len(repos))
        with open(dest, "w", encoding="utf-8") as out:
            for repo in repos:
                try:
                    if shutil.which("zstd") is None and repo in needs_zstd:
                        raise RuntimeError("zstd command missing")
                    got = sample_via_parquet(repo, dec, per_repo, out, keep)
                    notes.append("%s: %d rows via parquet Range reads" % (repo.split("/")[-1], got))
                except Exception as e:  # fall back to the datasets-server rows API
                    got = sample_via_rows_api(repo, dec, per_repo, out)
                    notes.append("%s: %d rows via rows API (%s)" % (repo.split("/")[-1], got, str(e)[:60]))
                n += got
        return {"files": [str(dest)], "records": n, "notes": "; ".join(notes)}
    files = [str(tok)]
    nshards = 0
    for repo in repos:
        for item in http.get_json(huggingface.tree_url(repo, "data")):
            if item.get("type") != "file" or not item["path"].endswith(".parquet"):
                continue
            dest = out_dir / repo.split("/")[-1] / item["path"]
            nshards += 1
            if dest.exists():
                continue
            http.download(huggingface.resolve_url(repo, item["path"]), dest, timeout=900)
            files.append(str(dest))
    return {"files": files[:50], "records": nshards, "notes": "%d parquet shards (token ids) + tokenizer.json" % nshards}
