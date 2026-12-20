"""Fetch iati-activity-narratives: the narrative text of IATI aid and development-finance activities.

Constructed source (method "extract"). The IATI Bulk Data Service keeps one zip of every dataset
(XML) registered with the IATI Registry (about 15,000 files, 13 GB unzipped). Each iati-activity
carries <narrative> elements: titles, general/objective/target-group descriptions, result and
indicator descriptions, document titles, transaction and budget descriptions, in many languages.
This fetcher keeps narratives of >= 8 words with the parent path (e.g. iati-activity/description).

Output: <dataset>.jsonl with one record per activity:
  {"dataset", "iati_identifier", "reporting_org", "fields": [{"path", "lang", "text"}]}

  limit=N    -> sample mode: N XML files spread evenly through the zip, read by HTTP Range (no full download)
  limit=None -> download the 0.8 GB zip, parse every file, write jsonl per file (resumable by file).
"""

import io
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from ofd import http

URL = "https://bulk-data.iatistandard.org/iati-data.zip"
XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"
MAX_FILE = 60_000_000  # skip pathological members in sample mode only


def activities(xml_bytes):
    """Yield one dict per iati-activity with its narrative fields."""
    stack, cur = [], None
    for ev, el in ET.iterparse(io.BytesIO(xml_bytes), events=("start", "end")):
        if ev == "start":
            stack.append(el.tag)
            if el.tag == "iati-activity":
                cur = {"iati_identifier": None, "reporting_org": el.get("reporting-org-ref"), "fields": []}
                seen = set()
            continue
        stack.pop()
        if cur is None:
            continue
        if el.tag == "iati-identifier":
            cur["iati_identifier"] = (el.text or "").strip()
        elif el.tag == "narrative":
            t = " ".join((el.text or "").split())
            if len(t.split()) >= 8 and t not in seen:  # titles are often repeated as the description: keep one copy
                seen.add(t)
                cur["fields"].append({"path": "/".join(stack[-3:]), "lang": el.get(XML_LANG), "text": t})
        elif el.tag == "iati-activity":
            if cur["fields"]:
                yield cur
            cur = None
            el.clear()


def _file(name, data, dest):
    n = 0
    with Path(dest).open("w", encoding="utf-8") as f:
        try:
            for a in activities(data):
                a["dataset"] = name
                f.write(json.dumps(a, ensure_ascii=False) + "\n")
                n += 1
        except ET.ParseError:
            pass
    return n


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, rows = [], 0
    if limit is not None:
        z = http.open_remote_zip(URL)
        xmls = [i for i in z.infolist() if i.filename.endswith(".xml") and 0 < i.file_size < MAX_FILE]
        step = max(1, len(xmls) // limit)
        for info in xmls[::step][:limit]:
            name = info.filename.rsplit("/", 1)[-1][:-4]
            dest = out_dir / (name + ".sample.jsonl")
            rows += _file(name, z.read(info), dest)
            files.append(str(dest))
        return {"files": files, "records": rows, "notes": "%d datasets of %d XML members" % (len(files), len(xmls))}
    zpath = out_dir / "iati-data.zip"
    if not zpath.exists():
        http.download(URL, zpath, resume=True)
    import zipfile

    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            if not info.filename.endswith(".xml"):
                continue
            name = info.filename.rsplit("/", 1)[-1][:-4]
            dest = out_dir / "jsonl" / (name + ".jsonl")
            files.append(str(dest))
            if dest.exists():
                continue
            dest.parent.mkdir(exist_ok=True)
            rows += _file(name, z.read(info), dest.with_suffix(".part"))
            dest.with_suffix(".part").rename(dest)
    return {"files": files[:50], "records": rows, "notes": "%d datasets" % len(files)}
