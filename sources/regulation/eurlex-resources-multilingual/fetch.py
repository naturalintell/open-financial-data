"""Fetch eurlex-resources-multilingual: EUR-Lex legislation, proposals and case law in all 24 EU languages (Hugging Face mirror).

Dataset joelniklaus/eurlex_resources (CC-BY-4.0, snapshot May 2023): one xz-compressed JSON-lines file per language and
resource type, 24 languages x 7 types, about 8.3 million document-language records. Record keys: celex, language, date,
title, text (the text carries a lot of layout whitespace).

  https://huggingface.co/datasets/joelniklaus/eurlex_resources/resolve/main/data/{lang}/{type}.jsonl.xz
  types: caselaw, decision, directive, intagr, proposal, recommendation, regulation

fetch(out_dir, limit=None)
  limit=N    -> sample mode: about N records, taken from the head of one German regulation, one Greek caselaw and one
                Finnish proposal file (only the first 1.5 MB of each xz file is downloaded and decoded)
  limit=None -> every file for every language (about 20 GB compressed, 180 GB uncompressed). Resumable: finished files are skipped.
"""

import json
import lzma
from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/joelniklaus/eurlex_resources/resolve/main/data/%s/%s.jsonl.xz"
LANGS = "bg cs da de el en es et fi fr ga hr hu it lt lv mt nl pl pt ro sk sl sv".split()
TYPES = ["caselaw", "decision", "directive", "intagr", "proposal", "recommendation", "regulation"]
SAMPLE_FILES = [("de", "regulation"), ("el", "caselaw"), ("fi", "proposal")]


def _sample(out_dir, limit):
    files, n = [], 0
    per = max(1, -(-limit // len(SAMPLE_FILES)))
    for lang, typ in SAMPLE_FILES:
        r = http.get(BASE % (lang, typ), max_bytes=1_500_000)
        try:
            raw = lzma.LZMADecompressor().decompress(r.content)  # partial stream decodes up to the cut
        except lzma.LZMAError as e:
            raise RuntimeError("cannot decode %s/%s: %s" % (lang, typ, e))
        dest = out_dir / ("%s_%s.sample.jsonl" % (lang, typ))
        k = 0
        with open(dest, "w", encoding="utf-8") as f:
            for line in raw.split(b"\n")[:-1]:  # last line may be cut
                if k >= per or n >= limit:
                    break
                rec = json.loads(line)
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                k += 1
                n += 1
        files.append(str(dest))
    return files, n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        files, n = _sample(out_dir, limit)
        return {"files": files, "records": n, "notes": "sample from the head of 3 files (de regulation, el caselaw, fi proposal)"}
    files, got, missing = [], 0, []
    for lang in LANGS:
        for typ in TYPES:
            dest = out_dir / lang / ("%s.jsonl.xz" % typ)
            if dest.exists():
                continue
            try:
                http.download(BASE % (lang, typ), dest, timeout=300)
            except http.FetchError as e:
                if e.status == 404:
                    missing.append("%s/%s" % (lang, typ))
                    continue
                raise
            got += 1
            if len(files) < 20:
                files.append(str(dest))
    return {"files": files, "records": got, "notes": "%d new files downloaded; missing: %s" % (got, missing)}
