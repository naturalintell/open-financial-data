"""Fetch opus-europarl-proceedings-multilingual: European Parliament plenary proceedings 1996-2011 (Europarl v8), monolingual sentence files per language from OPUS.

OPUS static file tree (object.pouta.csc.fi, no key): one gzip text file per language, one sentence per line, in document order.
  https://object.pouta.csc.fi/OPUS-Europarl/v8/mono/{lang}.txt.gz
Languages present: bg cs da de el en es et fi fr hu it lt lv nl pl pt ro sk sl sv

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the first N lines (sentences) of the English, German and French files; only the first ~1.5 MB of
                each gzip is downloaded (Range request) and decoded
  limit=None -> every language file in full (resumable: finished files are skipped)
"""

from ofd.kit import opus

URL = "https://object.pouta.csc.fi/OPUS-Europarl/v8/mono/%s.txt.gz"
LANGS = "bg cs da de el en es et fi fr hu it lt lv nl pl pt ro sk sl sv".split()
SAMPLE_LANGS = ["en", "de", "fr"]


def fetch(out_dir, limit=None):
    return opus.fetch_mono(out_dir, limit, URL, LANGS, SAMPLE_LANGS)
