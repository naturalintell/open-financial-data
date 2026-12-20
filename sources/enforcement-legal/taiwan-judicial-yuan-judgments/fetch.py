"""Fetch taiwan-judicial-yuan-judgments: Taiwan Judicial Yuan judgments open data (裁判書開放API).

Official API, spec 114.08.22 (https://opendata.judicial.gov.tw/api/Newses/42/file), all POST with a JSON body:
  Auth   https://data.judicial.gov.tw/jdg/api/Auth    {"user", "password"} -> {"Token": ...} (valid 6 hours) or {"error": "驗證失敗"}
  JList  https://data.judicial.gov.tw/jdg/api/JList   {"token"}            -> [{"date": "YYYY-MM-DD", "list": [jid, ...]}]
         (the judgments changed on the day 7 days before the call; each call returns that one day, so run daily to accumulate)
  JDoc   https://data.judicial.gov.tw/jdg/api/JDoc    {"token", "j": jid}  -> {"JID","JYEAR","JCASE","JNO","JDATE","JTITLE",
         "JFULLX": {"JFULLTYPE": "text"|"file", "JFULLCONTENT", "JFULLPDF"}, "ATTACHMENTS": [{"TITLE","URL"}]}
         or {"error": "查無資料..."} meaning the judgment was withdrawn: the local copy MUST be deleted (privacy rule of the spec).
The service answers only 00:00-06:00 Taiwan time (UTC 16:00-22:00). Registration is a free human step, so this raises
NeedsSetup until JUDICIAL_USER and JUDICIAL_PASSWORD are in .env.  Not verified live: data.judicial.gov.tw returns 403 to
non-Taiwan networks and needs an account, so field names follow the published spec only.

fetch(out_dir, limit=None)
  limit=N    -> N judgments from the newest day of the JList response
  limit=None -> every judgment in the JList response; a jid seen again on a later day overwrites the stored copy,
                a withdrawn jid deletes it, a jid already stored for the same or a later day is skipped (resumable)
"""

import hashlib
import json
from pathlib import Path

from ofd import config, http

BASE = "https://data.judicial.gov.tw/jdg/api/"


def _post(path, payload):
    body = http.request(BASE + path, json_body=payload, timeout=120).json()
    return body


def _safe(jid):
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in jid) + "_" + hashlib.md5(jid.encode("utf-8")).hexdigest()[:8]


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    user = config.require("JUDICIAL_USER", "Free member account at https://opendata.judicial.gov.tw (see manual_setup).")
    pwd = config.require("JUDICIAL_PASSWORD", "Password of the same account.")
    auth = _post("Auth", {"user": user, "password": pwd})
    token = auth.get("Token") or auth.get("token") if isinstance(auth, dict) else None
    if not token:
        raise RuntimeError(
            "Judicial Yuan Auth returned no token (%s): bad credentials, or outside the 00:00-06:00 "
            "Taiwan service window, or not reachable from outside Taiwan" % str(auth)[:120]
        )
    days = _post("JList", {"token": token})
    if not isinstance(days, list):
        raise RuntimeError("Unexpected JList response: %s" % str(days)[:200])
    (out_dir / "jlist.json").write_text(json.dumps(days, ensure_ascii=False), encoding="utf-8")
    files = [str(out_dir / "jlist.json")]
    n = removed = 0
    for day in sorted(days, key=lambda d: d.get("date", ""), reverse=True):
        for jid in day.get("list", []):
            if limit is not None and n >= limit:
                return {"files": files, "records": n, "notes": "sample (%d removed)" % removed}
            dest = out_dir / "jdoc" / (_safe(jid) + ".json")
            if dest.exists():
                try:
                    if json.loads(dest.read_text(encoding="utf-8")).get("_list_date", "") >= day.get("date", ""):
                        continue
                except ValueError:
                    pass
            doc = _post("JDoc", {"token": token, "j": jid})
            if not isinstance(doc, dict) or "error" in doc:
                if dest.exists():
                    dest.unlink()  # spec: withdrawn judgments must be deleted
                removed += 1
                continue
            doc["_list_date"] = day.get("date", "")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            files.append(str(dest))
            n += 1
    return {"files": files, "records": n, "notes": "judgments of the JList window fetched, %d withdrawn" % removed}
