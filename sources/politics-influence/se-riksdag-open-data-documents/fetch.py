"""Fetch se-riksdag-open-data-documents: the Swedish Riksdag's open document archive (plain-text bulk files).

The Riksdag publishes every parliamentary document since 1971 as one zip per document type and period, in several formats:
  https://data.riksdagen.se/dataset/dokument/{type}-{period}.text.zip       (plain text, one .txt per document)
  https://data.riksdagen.se/dataset/dokument/{type}-{period}.json.zip       (metadata incl. committee 'organ', plus HTML)
Types: prop (government bills), mot (motions), bet (committee reports), prot (chamber minutes), ip (interpellations),
frsrdg (questions), Skriftliga frågor, yttr (committee opinions), utskottsdokument, fpm (EU fact memos), rskr, sou/ds/kom ...
The list of files is read from the Riksdag's open-data page.

Output: text/{type}-{period}.text.zip (original archives) and docs/{type}-{period}.jsonl (document id, title, text).

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the 2026 government-bill archive (prop-2026-, ~5 MB), first N documents
  limit=None -> all core document types (prop, mot, bet, prot, ip, frsrdg, Skriftliga frågor, yttr, utskottsdokument, fpm, rskr), resumable
"""

import json
import re
import zipfile
from pathlib import Path
from urllib.parse import quote, unquote

from ofd import http

PAGE = "https://www.riksdagen.se/sv/dokument-och-lagar/riksdagens-oppna-data/dokument/"
BASE = "https://data.riksdagen.se/dataset/dokument/"
CORE = ("prop", "mot", "bet", "prot", "ip", "frsrdg", "Skriftliga frågor", "yttr", "utskottsdokument", "fpm", "rskr")


def _archives():
    html = http.get_text(PAGE)
    names = sorted(set(unquote(m) for m in re.findall(r"data\.riksdagen\.se/dataset/dokument/([^\"' <]*?\.text\.zip)", html)))
    return names


def _docs(zpath, limit):
    n = 0
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            text = z.read(info).decode("utf-8", "replace")
            first = text.strip().split("\n", 1)[0][:200]
            yield {"doc_id": Path(info.filename).stem, "title": first, "text": text}
            n += 1
            if limit is not None and n >= limit:
                return


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    names = _archives()
    if not names:
        raise RuntimeError("no Riksdag text.zip links found on " + PAGE)
    if limit is not None:
        names = ["prop-2026-.text.zip"]
    else:
        names = [n for n in names if n.split("-")[0].strip() in CORE or n.startswith("fpm")]
    files, total = [], 0
    for name in names:
        zdest = out_dir / "text" / name
        jdest = out_dir / "docs" / (name.replace(".text.zip", "") + ".jsonl")
        if limit is None and jdest.exists():
            files.append(str(jdest))
            continue
        http.download(BASE + quote(name), zdest, timeout=600)
        k = 0
        jdest.parent.mkdir(parents=True, exist_ok=True)
        with open(jdest, "w", encoding="utf-8") as fh:
            for d in _docs(zdest, limit):
                fh.write(json.dumps(d, ensure_ascii=False) + "\n")
                k += 1
        files.append(str(jdest))
        total += k
    return {"files": files[:20], "records": total, "notes": "%d documents from %d archives" % (total, len(names))}
