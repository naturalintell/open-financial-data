"""Fetch meetingbank-city-council-transcripts: MeetingBank (Hu et al., ACL 2023), segment-level transcripts of city council meetings
from Seattle, Boston, Denver, Long Beach, King County and Alameda, with the official agenda-item summaries.

Hugging Face dataset huuuyeah/meetingbank (CC BY-NC-SA 4.0). Files train.json, validation.json, test.json are JSON lines:
{"summary", "uid" (e.g. SeattleCityCouncil_06132016_Res 31669), "id", "transcript"}  (~115 MB in all).
The full MeetingBank (videos, audio, PDF minutes) lives at https://zenodo.org/records/7989108 and is described in the paper.

fetch(out_dir, limit=None)
  limit=N    -> sample: first ~N records of validation.json through a ranged read (about 3 MB)
  limit=None -> download the three files in full (resumable)
"""

from pathlib import Path

from ofd import http

BASE = "https://huggingface.co/datasets/huuuyeah/meetingbank/resolve/main/"
FILES = ["validation.json", "test.json", "train.json"]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit is not None:
        dest = out_dir / "validation.sample.jsonl"
        raw = http.get(BASE + FILES[0], max_bytes=max(400_000, limit * 14_000), timeout=120).content
        lines = raw.decode("utf8", "ignore").split("\n")[:-1]  # drop the cut-off last line
        lines = lines[:limit]
        dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return {
            "files": [str(dest)],
            "records": len(lines),
            "notes": "first %d records of validation.json (summary + transcript per agenda item)" % len(lines),
        }
    written = []
    for fn in FILES:
        written.append(http.download(BASE + fn, out_dir / fn)["path"])
    return {"files": written, "records": None, "notes": "three JSON-lines files, ~115 MB"}
