"""Fetch fed-reporting-forms: Federal Reserve Board Reporting Forms catalogue and instruction PDFs.

federalreserve.gov/apps/reportingforms lists ~140 regulatory reporting forms (FR Y-9C/9LP/9SP/14,
FR 2900, FR 2644, FFIEC 031/041/051 call report, FFIEC 101/102, Form 13F-adjacent, 3/4/5, G-FIN,
TA-1, MSD...) each with its OMB number, authorizing law, form PDF, line-item instructions and
every historical edition. Each form page names the statute that mandates it.

Files written:  index.html (full list), forms/<FORM_ID>.html (form page),
                pdf/<FORM_ID>__<guid>.<ext> (current + historical instruction/form PDFs; a few are zip/xlsx/xsd),
                manifest.jsonl (form id, label, guid, filename).

fetch(out_dir, limit=None)
  limit=N    -> sample: the first N forms that carry attachments, page HTML plus their first 2 attachments
  limit=None -> every form page and every attachment (resumable)
"""

import html
import json
import re
from pathlib import Path

from ofd import http

BASE = "https://www.federalreserve.gov"
LIST = BASE + "/apps/reportingforms/?pageNumber=1&pageSize=300&paginationPostback=True&reportTypesIdsJson=%5B%5D"
ATT = re.compile(r'<a[^>]*href="(/apps/reportingforms/Download/DownloadAttachment\?guid=([0-9a-f-]+))"[^>]*>(.*?)</a>', re.S)


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    (out_dir / "forms").mkdir(parents=True, exist_ok=True)
    (out_dir / "pdf").mkdir(parents=True, exist_ok=True)
    idx = out_dir / "index.html"
    if not idx.exists():
        idx.write_text(http.get_text(LIST, timeout=120), encoding="utf-8")
    ids = list(dict.fromkeys(re.findall(r"/apps/reportingforms/Report/Index/([A-Za-z0-9_-]+)", idx.read_text(encoding="utf-8"))))
    if not ids:
        raise RuntimeError("no forms found in the reporting forms list")
    files, atts, done = [], 0, 0
    with (out_dir / "manifest.jsonl").open("w", encoding="utf-8") as man:
        for fid in ids:
            page = out_dir / "forms" / (fid + ".html")
            if not page.exists():
                try:
                    page.write_text(http.get_text("%s/apps/reportingforms/Report/Index/%s" % (BASE, fid), timeout=120), encoding="utf-8")
                except http.FetchError as e:
                    if e.status == 404:  # a few listed ids (e.g. FR_2900_) have no page
                        continue
                    raise
            files.append(str(page))
            found = ATT.findall(page.read_text(encoding="utf-8"))
            if limit and not found:
                continue  # sample mode: keep going until `limit` forms with attachments are found
            done += 1
            for href, guid, label in found[:2] if limit else found:
                label = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", label))).strip()
                ext = (re.search(r"\.(\w{2,5})\)\s*$", label) or [None, "pdf"])[
                    1
                ].lower()  # label ends "(117.8 KB .PDF)"; a few are ZIP/XLSX/XSD
                dest = out_dir / "pdf" / ("%s__%s.%s" % (fid, guid, ext))
                if not dest.exists():
                    http.download(BASE + href.replace("&amp;", "&"), dest, timeout=180)
                man.write(json.dumps({"form": fid, "label": label, "guid": guid, "file": dest.name}) + "\n")
                files.append(str(dest))
                atts += 1
            if limit and done >= limit:
                break
    return {"files": files[:20], "records": done or len(ids), "notes": "%d forms with attachments, %d attachment PDFs" % (done, atts)}
