"""Fetch germany-open-legal-data-cases: German court decisions from Open Legal Data (Hugging Face, gated).

openlegaldata/court-decisions-germany has one Parquet "dump" per snapshot; the newest, dump-20260520, is 54 files
(10.7 GB, 423,941 decisions; columns include court, file_number, date, ecli, content (HTML) and markdown_content).
Smaller subsets dump-20260520-1k (1,000 rows) and dump-20260520-10k exist for testing.
The dataset is gated: a person must accept the terms on the dataset page and supply a Hugging Face read token as
HF_TOKEN in .env (see manual_setup in source.json). Parquet needs pyarrow/duckdb in the later parsing stage, so the
raw files are saved as is.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the 1k-row subset (one ~27 MB Parquet file); N is ignored beyond choosing sample mode
  limit=None -> every Parquet file of the newest full dump, resumable (existing files are skipped)
"""

from pathlib import Path

from ofd import config, http

REPO = "openlegaldata/court-decisions-germany"
API = "https://huggingface.co/api/datasets/" + REPO
FILE = "https://huggingface.co/datasets/" + REPO + "/resolve/main/%s"
DUMP = "dump-20260520"  # default; the newest dump-YYYYMMDD directory in the file listing is used when present


def fetch(out_dir, limit=None):
    token = config.require(
        "HF_TOKEN",
        "Gated dataset. Accept the terms at https://huggingface.co/datasets/%s then create a read token "
        "at https://huggingface.co/settings/tokens and add HF_TOKEN=... to .env." % REPO,
    )
    auth = {"Authorization": "Bearer " + token}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = http.get_json(API, params={"blobs": "true"}, headers=auth)
    names = sorted(s["rfilename"] for s in info["siblings"] if s["rfilename"].endswith(".parquet"))
    dumps = sorted({n.split("/")[0] for n in names if n.split("/")[0][5:].isdigit()})
    dump = dumps[-1] if dumps else DUMP
    if limit is not None:
        names = [n for n in names if n.startswith(dump + "-1k/")]
    else:
        names = [n for n in names if n.startswith(dump + "/")]
    paths = []
    for n in names:
        dest = out_dir / n
        if not dest.exists():
            http.download(FILE % n, dest, headers=auth)
        paths.append(str(dest))
    return {"files": paths[:20], "records": len(paths), "notes": "%d parquet files from %s" % (len(paths), dump)}
