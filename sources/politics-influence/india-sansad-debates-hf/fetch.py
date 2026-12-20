"""Fetch india-sansad-debates-hf: bebhuvan/sansad-debates on Hugging Face (CC BY 4.0).

Machine-read transcripts of Indian parliamentary proceedings from Digital Sansad (elibrary.sansad.in, sansad.in): Lok Sabha
debates 1952-2025, Rajya Sabha floor debates and question hour 1952-2026, pre-independence legislatures 1854-1947,
Provisional Parliament and committee reports. One JSON per sitting day or report:
data/<collection>/<year>/<doc_id>.json with metadata, page `chunks` and `full_markdown` (the chunks repeat the full text: about 59% of each file is duplicate).

fetch(out_dir, limit=None)
  limit=N    -> N whole JSON files spread over Lok Sabha years 1953-2025 and Rajya Sabha floor (1 directory listing per year)
  limit=None -> every JSON file in the English collections below (about 19 GB), resumable
"""

from pathlib import Path

from ofd import http
from ofd.kit import huggingface

DS = "bebhuvan/sansad-debates"
# English-language collections (the Hindi ones, rajya_sabha_hindi, are skipped)
COLLECTIONS = [
    "lok_sabha_debates_text",
    "rajya_sabha_floor",
    "rajya_sabha_english",
    "rajya_sabha_part-1_questions_and_answers",
    "legislative_assembly_1921_1947",
    "council_of_states_1921_1946",
    "indian_legislative_council_1854_1920",
    "provisional_parliament_1950_1952",
    "jpi_english",
    "reports",
    "books_eparlib",
    "budget_speeches",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    chosen = []
    if limit is not None:
        years = [
            ("lok_sabha_debates_text", 1953),
            ("rajya_sabha_floor", 1960),
            ("lok_sabha_debates_text", 1982),
            ("rajya_sabha_floor", 1990),
            ("lok_sabha_debates_text", 2012),
            ("rajya_sabha_floor", 2015),
            ("lok_sabha_debates_text", 1968),
            ("lok_sabha_debates_text", 1999),
            ("lok_sabha_debates_text", 2024),
        ]
        for coll, y in years[: max(1, limit)]:
            files = [f for f in huggingface.list_files(DS, "data/%s/%d" % (coll, y), recursive=False) if f["path"].endswith(".json")]
            if files:
                chosen.append(sorted(files, key=lambda f: f["path"])[len(files) // 2])
    else:
        for coll in COLLECTIONS:
            chosen += [f for f in huggingface.list_files(DS, "data/" + coll) if f["path"].endswith(".json")]
    files = []
    for f in chosen:
        dest = out_dir / f["path"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            http.download(huggingface.resolve_url(DS, f["path"]), dest, timeout=300)
        files.append(str(dest))
    total = sum(f["size"] for f in chosen)
    return {"files": files[:300], "records": len(chosen), "notes": "%d JSON files, %.1f GB" % (len(chosen), total / 1e9)}
