"""Fetch hong-kong-elegislation-hkel: Hong Kong e-Legislation (HKeL) bulk XML, English edition, Department of Justice.

Four zip files on data.one.gov.hk (listed on data.gov.hk dataset hk-doj-hkel-legislation-current):
  hkel_c_leg_cap_1_cap_300_en.zip, hkel_c_leg_cap_301_cap_600_en.zip, hkel_c_leg_cap_601_cap_end_en.zip
  (principal ordinances and their subsidiary legislation, one XML per chapter version) and
  hkel_c_instruments_en.zip (amending and other instruments).
Chinese editions (zh-Hant, zh-Hans) exist at the same path with the language suffix swapped.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: read N members from the middle zip (caps 301-600, which holds the Securities and
                Futures Ordinance, Cap. 571) through HTTP Range requests; nothing large is downloaded
  limit=None -> download all four English zips (about 980 MB; resumable) into out_dir
"""

from pathlib import Path

from ofd import http

BASE = "https://resource.data.one.gov.hk/doj/data/"
ZIPS = [
    "hkel_c_leg_cap_1_cap_300_en.zip",
    "hkel_c_leg_cap_301_cap_600_en.zip",
    "hkel_c_leg_cap_601_cap_end_en.zip",
    "hkel_c_instruments_en.zip",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if limit:
        z = http.open_remote_zip(BASE + ZIPS[1])
        names = [n for n in z.namelist() if n.endswith(".xml")]
        # spread the sample over the archive instead of taking only the first alphabetical entries
        step = max(1, len(names) // limit)
        files, n = [], 0
        for name in names[::step][:limit]:
            dest = out_dir / name.replace("\\", "/")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(name))
            files.append(str(dest))
            n += 1
        return {"files": files[:20], "records": n, "notes": "%d of %d XML members of %s" % (n, len(names), ZIPS[1])}
    files = []
    for name in ZIPS:
        dest = out_dir / name
        if not dest.exists():
            http.download(BASE + name, dest, timeout=600)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "4 zips, not extracted"}
