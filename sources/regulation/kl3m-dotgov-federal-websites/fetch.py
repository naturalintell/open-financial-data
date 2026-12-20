"""Fetch kl3m-dotgov-federal-websites: US financial regulators and Treasury websites (cftc.gov, federalreserve.gov, irs.gov, occ.gov, fdic.gov, sec.gov, treasury.gov, bls.gov) from the KL3M .gov crawl.

Hugging Face dataset(s) alea-institute/kl3m-data-dotgov-www.cftc.gov, alea-institute/kl3m-data-dotgov-www.federalreserve.gov, alea-institute/kl3m-data-dotgov-www.irs.gov, alea-institute/kl3m-data-dotgov-www.occ.gov, alea-institute/kl3m-data-dotgov-www.fdic.gov, alea-institute/kl3m-data-dotgov-www.sec.gov, alea-institute/kl3m-data-dotgov-home.treasury.gov, alea-institute/kl3m-data-dotgov-www.fiscal.treasury.gov, alea-institute/kl3m-data-dotgov-stats.bls.gov (ALEA Institute KL3M Data Project; CC BY 4.0 compilation of US-government and other
public-domain / openly licensed documents). Rows are parquet: identifier (the original s3://data.kl3m.ai/... key, which names
the source document and its site or docket), dataset, mime_type and "tokens": the document text already tokenized with the
open kl3m-004-128k-cased byte-level BPE tokenizer (the text itself is not stored; it decodes losslessly up to NFKC
normalisation). The same document often appears twice (text/plain and text/markdown extractions).
The crawl is split into one repo per website (alea-institute/kl3m-data-dotgov-<hostname>, about 600 hosts); this source uses the finance hosts only.

fetch(out_dir, limit=None)
  limit=N    -> about N rows decoded back to text, read straight from the parquet files on the Hugging Face CDN with HTTP
                Range requests (footer + one row group per sampled file, using the pure-stdlib parquet reader in ofd.kit.parquet:
                SNAPPY and ZSTD pages; ZSTD needs the `zstd` command, otherwise the datasets-server rows API is used).
                Written as JSON lines {identifier, mime_type, n_tokens, text}.
  limit=None -> every parquet shard of the repo(s) as downloaded (resumable, raw token ids) plus the tokenizer. Reading the
                parquet needs pyarrow and decoding needs the `tokenizers` package or ofd.kit.kl3m.Decoder (later-stage steps).
"""

from ofd.kit import kl3m

REPOS = [
    "alea-institute/kl3m-data-dotgov-www.cftc.gov",
    "alea-institute/kl3m-data-dotgov-www.federalreserve.gov",
    "alea-institute/kl3m-data-dotgov-www.irs.gov",
    "alea-institute/kl3m-data-dotgov-www.occ.gov",
    "alea-institute/kl3m-data-dotgov-www.fdic.gov",
    "alea-institute/kl3m-data-dotgov-www.sec.gov",
    "alea-institute/kl3m-data-dotgov-home.treasury.gov",
    "alea-institute/kl3m-data-dotgov-www.fiscal.treasury.gov",
    "alea-institute/kl3m-data-dotgov-stats.bls.gov",
]
KEEP = None  # optional identifier-substring filter applied in sample mode (None = keep all)


def fetch(out_dir, limit=None):
    return kl3m.fetch(out_dir, limit, REPOS, keep=KEEP)
