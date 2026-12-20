"""Fetch openfda-device-bulk: openFDA medical device datasets from the openFDA bulk download files.

Index: https://api.fda.gov/download.json lists every dataset and its zip partitions
(https://download.open.fda.gov/<path>/<name>-NNNN-of-MMMM.json.zip). Each zip holds one JSON file
{"meta": {...}, "results": [ ... ]}. Datasets used:
  device/510k (premarket notifications), device/pma (premarket approvals), device/classification, device/recall,
  device/enforcement (device recall enforcement reports), device/registrationlisting (establishment registrations)

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N*8 KB of the first partition of every dataset, read from the remote zip by
                HTTP Range (saved as <dataset>-head.json, truncated mid-record on purpose: it is a sample)
  limit=None -> every partition of every dataset, saved as the original zip (resumable: existing files skipped)
"""

from pathlib import Path

from ofd import http

INDEX = "https://api.fda.gov/download.json"
DATASETS = ["device/510k", "device/pma", "device/classification", "device/recall", "device/enforcement", "device/registrationlisting"]


def _node(index, path):
    n = index["results"]
    for p in path.split("/"):
        n = n[p]
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    index = http.get_json(INDEX)
    files, parts, records = [], 0, 0
    for path in DATASETS:
        info = _node(index, path)
        name = path.replace("/", "-")
        if limit is not None:
            part = info["partitions"][0]
            z = http.open_remote_zip(part["file"])
            member = z.namelist()[0]
            dest = out_dir / (name + "-head.json")
            with z.open(member) as src:
                blob = src.read(limit * 8192)
            dest.write_bytes(blob)
            records += blob.count(b"\n    {")  # results are pretty-printed at 4-space indent
            files.append(str(dest))
            parts += 1
            continue
        for part in info["partitions"]:
            rel = part["file"].split("download.open.fda.gov/", 1)[1].replace("/", "__")
            dest = out_dir / rel
            if not dest.exists():
                http.download(part["file"], dest, timeout=300)
            files.append(str(dest))
            parts += 1
    return {
        "files": files,
        "records": records,
        "notes": "%d files; index export dates e.g. %s" % (parts, _node(index, DATASETS[0]).get("export_date")),
    }
