"""Fetch brazil-repojus-court-decisions-hf: RepoJus, 13.5M Brazilian court and administrative decisions as parquet (Hugging Face).

Dataset andrebadini/repojus (CC-BY-4.0, ungated). Layout: data/v3/p_tribunal=<SIGLA>/p_ano=<YYYY>/part-00000.parquet (zstd),
columns doc_id, tribunal, segmento, tipo_decisao, processo, relator, orgao_julgador, ramo_direito, data_julgamento,
texto_integral (full text), texto_busca (ementa), texto_chars, url, ... ; counts.csv gives rows per tribunal and year.

The shards are saved as the raw parquet files (decoding needs pyarrow/duckdb, which the later parsing stage has).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N smallest shards of the CVM and CARF (tax appeals council) partitions
  limit=None -> every shard of every tribunal except those in EXCLUDE (labour, electoral and military courts, and STJ, which
                is collected from the STJ's own portal as brazil-stj-integras-decisoes); resumable, existing files skipped
"""

from pathlib import Path

from ofd import http

REPO = "andrebadini/repojus"
TREE = "https://huggingface.co/api/datasets/%s/tree/main/data/v3" % REPO
RAW = "https://huggingface.co/datasets/%s/resolve/main/" % REPO
EXCLUDE_PREFIX = ("TRT", "TST", "TRE", "TJMM", "TJMR", "TJMSP", "STM", "STJ", "TCU", "TCE")
# labour, electoral, military courts (state military: TJMMG, TJMRS, TJMSP; NOT the state courts TJMG, TJMT, TJMS);
# STJ and TCU have their own sources; audit courts are not counted
EXCLUDE = ("ANEEL",)
SAMPLE_FROM = ("CVM", "CARF")


def _tribunals():
    return [d["path"].split("p_tribunal=")[1] for d in http.get_json(TREE) if d["type"] == "directory"]


def _shards(tribunal):
    out = []
    for e in http.get_json(TREE + "/p_tribunal=" + tribunal, params={"recursive": "true"}):
        if e["type"] == "file" and e["path"].endswith(".parquet"):
            out.append((e["path"], e.get("size", 0)))
    return out


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    counts = out_dir / "counts.csv"
    if not counts.exists():
        http.download(RAW + "counts.csv", counts)
    files.append(str(counts))
    if limit is not None:
        pool = []
        for t in SAMPLE_FROM:
            pool += _shards(t)
        todo = sorted(pool, key=lambda x: x[1])[:limit]
    else:
        todo = []
        for t in _tribunals():
            if t in EXCLUDE or t.startswith(EXCLUDE_PREFIX):
                continue
            todo += _shards(t)
    n = 0
    for path, size in todo:
        dest = out_dir / path
        if not dest.exists() or dest.stat().st_size == 0:
            dest.parent.mkdir(parents=True, exist_ok=True)
            http.download(RAW + path, dest)
        files.append(str(dest))
        n += 1
    return {"files": files[:30], "records": n, "notes": "%d parquet shards" % n}
