"""Fetch ia-us-state-bank-department-reports: US state banking department, bank commissioner and superintendent of banks annual reports (Internet Archive OCR, 1830s-1990s)

Internet Archive full text (the OCR file <identifier>_djvu.txt) for every item matching one advancedsearch query.
No keys are needed. archive.org asks clients to stay polite, so the shared helper throttles per host.

  query: title:("bank commissioner" OR "bank commissioners" OR "superintendent of banks" OR "superintendent of banking" OR "banking department" OR "department of banking" OR "commissioner of banking" OR "bank examiner" OR "banking commissioner" OR "bank examiners" OR "commissioner of banks") AND mediatype:texts AND NOT title:("v." OR court OR hearing OR hearings) AND NOT identifier:gov.uscourts* AND NOT collection:(legislaturesofindia)

fetch(out_dir, limit=None)
  limit=N    -> N items spread evenly across the date-sorted result list (so the sample spans eras), each text capped at 2 MB
  limit=None -> every matching item's OCR text, plus index.jsonl with the search metadata (resumable: existing files skipped)
"""

from ofd.kit import archive_org

QUERY = 'title:("bank commissioner" OR "bank commissioners" OR "superintendent of banks" OR "superintendent of banking" OR "banking department" OR "department of banking" OR "commissioner of banking" OR "bank examiner" OR "banking commissioner" OR "bank examiners" OR "commissioner of banks") AND mediatype:texts AND NOT title:("v." OR court OR hearing OR hearings) AND NOT identifier:gov.uscourts* AND NOT collection:(legislaturesofindia)'


def fetch(out_dir, limit=None):
    return archive_org.fetch_ocr_text(out_dir, limit, QUERY)
