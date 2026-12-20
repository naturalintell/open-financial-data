"""Fetch fema-disaster-assistance-and-nfip-reference: OpenFEMA disaster declarations, individual assistance and NFIP reference tables.

Datasets (all OpenFEMA bulk CSV; names, versions and file URLs are read live from the OpenFemaDataSets catalogue):
  IndividualsAndHouseholdsProgramValidRegistrations  26.3M household registrations after declared disasters
  IndividualAssistanceHousingRegistrantsLargeDisasters  6.4M registrants for large disasters (damage, insurance, aid)
  IndividualAssistanceMultipleLossFloodProperties     1.1M repetitive flood-loss properties
  HousingAssistanceOwners / HousingAssistanceRenters   housing assistance by ZIP and declaration
  DisasterDeclarationsSummaries                        every federal disaster declaration (join key for all FEMA data)
  FemaWebDisasterSummaries                             financial summary per disaster
  NfipMultipleLossProperties, NfipCommunityStatusBook, NfipResidentialPenetrationRates   NFIP reference tables

fetch(out_dir, limit=None)
  limit=N    -> sample mode: first ~N rows of each dataset (byte-range of the same CSV, cut at a whole line)
  limit=None -> every file in full, resumable through .part files
"""

from pathlib import Path

from ofd import http

CATALOGUE = "https://www.fema.gov/api/open/v1/OpenFemaDataSets"
DATASETS = [
    "DisasterDeclarationsSummaries",
    "FemaWebDisasterSummaries",
    "NfipCommunityStatusBook",
    "NfipMultipleLossProperties",
    "NfipResidentialPenetrationRates",
    "HousingAssistanceOwners",
    "HousingAssistanceRenters",
    "IndividualAssistanceMultipleLossFloodProperties",
    "IndividualAssistanceHousingRegistrantsLargeDisasters",
    "IndividualsAndHouseholdsProgramValidRegistrations",
]
BYTES_PER_ROW = 450


def _csv_url(name):
    rows = http.get_json(CATALOGUE, params={"$filter": "name eq '%s'" % name, "$select": "name,version,recordCount,distribution"})[
        "OpenFemaDataSets"
    ]
    if not rows:
        raise RuntimeError("dataset %s not found in OpenFEMA catalogue (renamed or retired?)" % name)
    csv = [d["accessURL"] for d in rows[0]["distribution"] if d.get("format") == "csv"]
    return csv[0], rows[0].get("recordCount")


def fetch(out_dir, limit=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, records, notes = [], 0, []
    for name in DATASETS:
        url, count = _csv_url(name)
        dest = out_dir / (name + ".csv")
        if limit is None:
            if not dest.exists():
                http.download(url, dest, timeout=300)
            rows = count
        else:
            http.download(url, dest, max_bytes=limit * BYTES_PER_ROW + 4096, resume=False)
            data = dest.read_bytes()
            data = data[: data.rfind(b"\n") + 1] if b"\n" in data else data
            dest.write_bytes(data)
            rows = max(data.count(b"\n") - 1, 0)
        records += rows or 0
        files.append(str(dest))
        notes.append("%s %s rows" % (name, rows))
    return {"files": files, "records": records, "notes": "; ".join(notes)}
