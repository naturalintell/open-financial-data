"""Fetch france-hatvp-open-data: France's HATVP open data - the lobbyist register (AGORA) and officials' declarations.

HATVP (Haute Autorite pour la transparence de la vie publique) publishes:
  agora/opendata/agora_repertoire_opendata.json   AGORA register: every lobbying organisation, its leaders, staff,
                                                  clients, annual activity reports (themes, targeted officials, spend bands)
  agora/opendata/csv/Vues_Separees_CSV.zip        the same register as separate CSV tables
  livraison/merge/declarations.xml                declarations of interests and assets of ~16,000 French officials
                                                  (ministers, MPs, mayors, ...): mandates, directorships, shareholdings, income
  livraison/opendata/liste.csv                    index of every declaration with type, mandate and dossier URL

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first N MiB of each big file (HTTP Range); the small ones in full
  limit=None -> complete files (resumable)
"""

from pathlib import Path

from ofd import http

BASE = "https://www.hatvp.fr/"
FILES = [
    "livraison/opendata/liste.csv",
    "agora/opendata/csv/Vues_Separees_CSV.zip",
    "agora/opendata/agora_repertoire_opendata.json",
    "livraison/merge/declarations.xml",
]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = []
    for rel in FILES:
        dest = out_dir / Path(rel).name
        if limit is None:
            if not dest.exists():
                http.download(BASE + rel, dest, timeout=300)
        elif rel.endswith(".zip"):
            http.download(BASE + rel, dest)  # 14 MB: kept whole so the sample shows the real table layout
        else:
            raw = http.get(BASE + rel, max_bytes=limit * 1024 * 1024, timeout=120).content
            dest.write_bytes(raw)
        files.append(str(dest))
    return {"files": files, "records": len(files), "notes": "limit = MiB per large file in sample mode"}
