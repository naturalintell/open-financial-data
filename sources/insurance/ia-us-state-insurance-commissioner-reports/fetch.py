"""Fetch ia-us-state-insurance-commissioner-reports: US state and Canadian provincial insurance commissioner and superintendent annual reports (Internet Archive OCR, 1850s-2000s)

Internet Archive full text (the OCR file <identifier>_djvu.txt) for every item matching one advancedsearch query.
No keys are needed. archive.org asks clients to stay polite, so the shared helper throttles per host.

  query: title:(insurance) AND title:(commissioner OR superintendent OR "insurance department" OR "department of insurance") AND title:(report OR reports) AND mediatype:texts AND NOT title:("v." OR court OR proceedings OR hearing OR hearings OR employees) AND NOT identifier:gov.uscourts* AND NOT collection:(legislaturesofindia)

fetch(out_dir, limit=None)
  limit=N    -> N items spread evenly across the date-sorted result list (so the sample spans eras), each text capped at 2 MB
  limit=None -> every matching item's OCR text, plus index.jsonl with the search metadata (resumable: existing files skipped)
"""

from ofd.kit import archive_org

QUERY = 'title:(insurance) AND title:(commissioner OR superintendent OR "insurance department" OR "department of insurance") AND title:(report OR reports) AND mediatype:texts AND NOT title:("v." OR court OR proceedings OR hearing OR hearings OR employees) AND NOT identifier:gov.uscourts* AND NOT collection:(legislaturesofindia)'


def fetch(out_dir, limit=None):
    return archive_org.fetch_ocr_text(out_dir, limit, QUERY)
