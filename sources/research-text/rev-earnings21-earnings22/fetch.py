"""Fetch rev-earnings21-earnings22: Rev.com Earnings-21 and Earnings-22 earnings-call ASR benchmark transcripts.

Source: github.com/revdotcom/speech-datasets (CC BY-SA 4.0), directories earnings21 (44 calls, 39 h) and
earnings22 (125 calls, 119 h). Each call has a human (Rev) verbatim transcript in .nlp form: one token per line,
pipe separated (token|speaker|ts|endTs|punctuation|case|tags|wer_tags).

Per call the fetcher writes txt/<set>/<file_id>.txt: the transcript rebuilt as running text with a speaker-turn
break wherever the speaker id changes (token + punctuation, stdlib only). It also saves the metadata CSVs
(ticker, country, sector, quarter, duration). The mp3 audio in the repo is NOT downloaded: the transcripts are
the corpus content and the audio is 4 GB.

fetch(out_dir, limit=None)
  limit=N    -> N transcripts (alternating earnings21 / earnings22)
  limit=None -> all 169 transcripts
"""

from pathlib import Path

from ofd import http

RAW = "https://raw.githubusercontent.com/revdotcom/speech-datasets/main/"
TREE = "https://api.github.com/repos/revdotcom/speech-datasets/git/trees/main?recursive=1"


def _paths():
    tree = http.get_json(TREE)
    e21 = sorted(
        t["path"] for t in tree["tree"] if t["path"].startswith("earnings21/transcripts/nlp_references/") and t["path"].endswith(".nlp")
    )
    e22 = sorted(
        t["path"] for t in tree["tree"] if t["path"].startswith("earnings22/transcripts/nlp_references/") and t["path"].endswith(".nlp")
    )
    return e21, e22


def nlp_to_text(nlp):
    out, last, first = [], None, True
    for line in nlp.splitlines()[1:]:
        parts = line.split("|")
        if len(parts) < 5 or not parts[0]:
            continue
        tok, spk, punct = parts[0], parts[1], parts[4]
        if spk != last and not first:
            out.append("\n\n")
        elif not first:
            out.append(" ")
        out.append(tok + punct)
        last, first = spk, False
    return "".join(out) + "\n"


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "txt").mkdir(parents=True, exist_ok=True)
    files = []
    for meta in ("earnings21/earnings21-file-metadata.csv", "earnings22/metadata.csv", "earnings21/LICENSE.md"):
        dest = out_dir / meta.replace("/", "__")
        if not dest.exists():
            http.download(RAW + meta, dest)
        files.append(str(dest))
    e21, e22 = _paths()
    order = []
    for i in range(max(len(e21), len(e22))):
        if i < len(e21):
            order.append(e21[i])
        if i < len(e22):
            order.append(e22[i])
    if limit is not None:
        order = order[:limit]
    n = words = 0
    for path in order:
        sub = path.split("/")[0]
        fid = path.rsplit("/", 1)[-1][:-4]
        dest = out_dir / "txt" / sub / (fid + ".txt")
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(nlp_to_text(http.get_text(RAW + path)), encoding="utf-8")
        words += len(dest.read_text(encoding="utf-8").split())
        files.append(str(dest))
        n += 1
    return {
        "files": files,
        "records": n,
        "notes": "%d transcripts, %d words (earnings21 %d + earnings22 %d available)" % (n, words, len(e21), len(e22)),
    }
