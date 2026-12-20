"""Fetch unified-agenda: the Unified Agenda of Regulatory and Deregulatory Actions, every semi-annual edition, from reginfo.gov XML.

Reads the list page https://www.reginfo.gov/public/do/eAgendaXmlReport for the file names (REGINFO_RIN_DATA_YYYYMM.xml,
Spring = 04, Fall = 10; 1995-present) and downloads each file from XMLViewFileAction. One <RIN_INFO> element per rule.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: the N newest editions
  limit=None -> every edition, 1995-present (resumable: existing files are skipped)
"""

import re
from pathlib import Path

from ofd import http

LIST = "https://www.reginfo.gov/public/do/eAgendaXmlReport"
FILE = "https://www.reginfo.gov/public/do/XMLViewFileAction?f=%s"
NAME = re.compile(r"f=(REGINFO_RIN_DATA_\d{4,6}\.xml)")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    names = sorted(set(NAME.findall(http.get_text(LIST))), reverse=True)
    if not names:
        raise RuntimeError("no REGINFO_RIN_DATA_*.xml links found on %s" % LIST)
    if limit is not None:
        names = names[:limit]
    files, rules, nbytes = [], 0, 0
    for name in names:
        dest = out_dir / name
        if not dest.exists():
            http.download(FILE % name, dest)
        head = dest.read_bytes()[:200]
        if b"<?xml" not in head:
            dest.unlink()
            raise RuntimeError("%s did not return XML: the site may be blocking this client" % name)
        files.append(str(dest))
        nbytes += dest.stat().st_size
        rules += dest.read_bytes().count(b"<RIN_INFO>")
    return {"files": files[:20], "records": rules, "notes": "%d editions, %d rule entries, %.1f MB" % (len(names), rules, nbytes / 1e6)}
