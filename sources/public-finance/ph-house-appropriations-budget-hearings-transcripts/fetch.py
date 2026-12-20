"""Fetch ph-house-appropriations-budget-hearings-transcripts: machine transcripts of the Philippine House Committee on
Appropriations FY2027 budget briefings and hearings (BetterGov.ph, Hugging Face, CC0).

The House streams every budget hearing on YouTube; BetterGov.ph downloaded the audio, transcribed it with Deepgram
nova-3 in 30-minute chunks with speaker diarisation, and published per-hearing JSON next to parquet tables:
  raw/<videoId>/transcript.json   timed, speaker-labelled segments (the verbatim text; used here)
  raw/<videoId>/meta.json         hearing title, date, agency, channel
  raw/<videoId>/sections.json     LLM-written timeline of sections (derived, not counted as text)
  raw/<videoId>/brief.json        LLM-written brief (derived)
  manifest.json                   build facts and pipeline commit

fetch(out_dir, limit=None)
  limit=N    -> the manifest plus transcript.json and meta.json of the first N hearings
  limit=None -> all 40 hearings (about 15 MB); files that exist are skipped
"""

from pathlib import Path

from ofd import http

REPO = "bettergovph/house-budget-hearings-2027"
RESOLVE = "https://huggingface.co/datasets/%s/resolve/main/" % REPO
TREE = "https://huggingface.co/api/datasets/%s" % REPO
PER_HEARING = ["transcript.json", "meta.json"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    http.download(RESOLVE + "manifest.json", out_dir / "manifest.json")
    info = http.get_json(TREE)
    ids = sorted({s["rfilename"].split("/")[1] for s in info.get("siblings", []) if s["rfilename"].startswith("raw/")})
    if limit is not None:
        ids = ids[:limit]
    files, n = [str(out_dir / "manifest.json")], 0
    for vid in ids:
        for name in PER_HEARING:
            dest = out_dir / "raw" / vid / name
            if not dest.exists():
                try:
                    http.download(RESOLVE + "raw/%s/%s" % (vid, name), dest)
                except http.FetchError as e:
                    if e.status == 404:
                        continue
                    raise
            files.append(str(dest))
        n += 1
    return {"files": files, "records": n, "notes": "%d hearings of %d listed" % (n, len(ids))}
