"""Fetch archive-org-commercial-financial-chronicle: The Commercial and Financial Chronicle (1865-1961): weekly US financial newspaper, one OCR text per issue.

Internet Archive full text (the OCR file <identifier>_djvu.txt) for every item matching one advancedsearch query.
No keys are needed. archive.org asks clients to stay polite, so the shared helper throttles per host.

  query: collection:pub_commercial-and-financial-chronicle

fetch(out_dir, limit=None)
  limit=N    -> N items spread evenly across the date-sorted result list (so the sample spans eras), each text capped at 2 MB
  limit=None -> every matching item's OCR text, plus index.jsonl with the search metadata (resumable: existing files skipped)
"""

from ofd.kit import archive_org

QUERY = "collection:pub_commercial-and-financial-chronicle"


def fetch(out_dir, limit=None):
    return archive_org.fetch_ocr_text(out_dir, limit, QUERY, even_sample=False, skip_status=(403, 404))
