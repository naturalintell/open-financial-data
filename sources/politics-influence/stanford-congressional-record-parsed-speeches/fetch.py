"""Fetch stanford-congressional-record-parsed-speeches: Congressional Record for the 43rd-114th Congresses, parsed speeches.

Gentzkow, Shapiro and Taddy, Stanford Libraries Social Science Data Collection (https://data.stanford.edu/congress_text),
ODC-By licence, hosted on stacks.stanford.edu (no login):
  hein-bound.zip   bound edition, 43rd-111th Congress (1873-2011): speeches_NNN.txt, descr_NNN.txt, NNN_SpeakerMap.txt (7.6 GB zip)
  hein-daily.zip   daily edition, 97th-114th Congress (1981-2017) (2.8 GB zip)
Each zip also holds bigram count tables (byspeaker_*gram, byparty_*gram) that are derived data; they are skipped here.
Members are streamed straight out of the remote zip with HTTP Range, so the 10 GB of zips are never stored.
  speeches_NNN.txt   speech_id|speech   (full text of each floor speech)
  descr_NNN.txt      speech_id|chamber|date|number_within_file|speaker|first_name|last_name|state|gender|line_start|line_end|file|char_count|word_count
  NNN_SpeakerMap.txt speakerid|speech_id|lastname|firstname|chamber|state|gender|party|district|nonvoting  (bioguide-style speaker ids)

Output: <edition>/<member filename>
fetch(out_dir, limit=None)
  limit=N    -> speeches and descr files of the 111th and 43rd bound congress (the 43rd needs the offset fix), each cut at N MB
  limit=None -> all speeches/descr/SpeakerMap members of both zips, about 15 GB uncompressed, resumable
"""

import copy
import re
import zipfile
from pathlib import Path

from ofd import http

BASE = "https://stacks.stanford.edu/file/druid:md374tz9962/"
KEEP = re.compile(r"(speeches_\d+|descr_\d+|\d+_SpeakerMap)\.txt$")


def _open(z, info):
    """Open a member, trying its offset less 0, 1 or 2 times 2**32 until the local header checks out."""
    for k in range(3):
        trial = copy.copy(info)
        trial.header_offset = info.header_offset - k * 2**32
        if trial.header_offset < 0:
            break
        try:
            return z.open(trial)
        except zipfile.BadZipFile:
            continue
    return z.open(info)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    files, n = [], 0
    for edition in ("hein-bound", "hein-daily"):
        if limit is not None and edition == "hein-daily":
            break
        z = http.open_remote_zip(BASE + edition + ".zip")
        size = http.content_length(BASE + edition + ".zip") or 0
        members = [i for i in z.infolist() if not i.is_dir() and "__MACOSX" not in i.filename and KEEP.search(i.filename)]
        if limit is not None:
            members = [i for i in members if re.search(r"_(111|043)\.txt$", i.filename)]
        for info in members:
            # Some zip64 offsets in these archives are a multiple of 2**32 too large: _open tries the corrections.
            if size and info.header_offset >= size:
                info.header_offset -= 2**32
            dest = out_dir / edition / Path(info.filename).name
            if dest.exists() and limit is None:
                files.append(str(dest))
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            cap = limit * 1024 * 1024 if limit is not None else None
            written = 0
            with _open(z, info) as src, open(dest, "wb") as out:
                while True:
                    chunk = src.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
                    written += len(chunk)
                    if cap and written >= cap:
                        break
            files.append(str(dest))
            n += 1
    return {"files": files, "records": n, "notes": "%d members (sample cut at %s MB each)" % (n, limit)}
