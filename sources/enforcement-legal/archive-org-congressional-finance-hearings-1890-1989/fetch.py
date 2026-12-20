"""Fetch archive-org-congressional-finance-hearings-1890-1989: US congressional hearings and investigations on banking,
securities, money, taxation and economic concentration, 1890-1989, as OCR text from the Internet Archive.

One OCR file (<identifier>_djvu.txt) per item matching one advancedsearch query (no key; archive.org asks clients to stay
polite and the shared helper throttles per host). Core of the set: Pujo "Money Trust Investigation" (1912-13), Senate
Banking "Stock Exchange Practices" (Pecora, 1932-34), TNEC "Investigation of Concentration of Economic Power" (1938-41),
Banking and Currency, Finance and Banking, Housing and Urban Affairs committee hearings, and 1980s microform hearings on
S&L, tax reform and deposit insurance. Hearings from 1990 onward are in congressional-hearings (govinfo).

  query: mediatype:texts AND date:[1850-01-01 TO 1989-12-31] AND (title:("stock exchange practices") OR title:("investigation of concentration of economic power") OR title:("money trust investigation") OR title:("hearings before the committee on banking and currency") OR title:("hearings before the committee on banking, housing") OR title:("hearings before the committee on finance") OR (title:(hearings) AND (title:(banking) OR title:(currency) OR title:("stock exchange") OR title:(securities) OR title:("federal reserve") OR title:(bankruptcy) OR title:("investment trusts") OR title:("investment company") OR title:("monetary") OR title:("gold reserve") OR title:("housing finance") OR title:("bank holding") OR title:("savings and loan") OR title:("insurance companies") OR title:(taxation) OR title:("revenue act") OR title:("tax reform") OR title:("tax") OR title:("public debt") OR title:("debt limit") OR title:("financial institutions"))) OR (title:("investigation of") AND (title:("financial condition") OR title:("economic problems") OR title:("stock exchange") OR title:("securities") OR title:("insurance")))) AND NOT collection:(cia-reading-room OR eric OR ericdocs) AND NOT identifier:(CIA* OR ERIC*)

fetch(out_dir, limit=None)
  limit=N    -> N items spread evenly across the date-sorted result list (spans 1890s to 1980s), each text capped at 2 MB
  limit=None -> every matching item's OCR text, plus index.jsonl with the search metadata (resumable: existing files skipped)
"""

from ofd.kit import archive_org

QUERY = 'mediatype:texts AND date:[1850-01-01 TO 1989-12-31] AND (title:("stock exchange practices") OR title:("investigation of concentration of economic power") OR title:("money trust investigation") OR title:("hearings before the committee on banking and currency") OR title:("hearings before the committee on banking, housing") OR title:("hearings before the committee on finance") OR (title:(hearings) AND (title:(banking) OR title:(currency) OR title:("stock exchange") OR title:(securities) OR title:("federal reserve") OR title:(bankruptcy) OR title:("investment trusts") OR title:("investment company") OR title:("monetary") OR title:("gold reserve") OR title:("housing finance") OR title:("bank holding") OR title:("savings and loan") OR title:("insurance companies") OR title:(taxation) OR title:("revenue act") OR title:("tax reform") OR title:("tax") OR title:("public debt") OR title:("debt limit") OR title:("financial institutions"))) OR (title:("investigation of") AND (title:("financial condition") OR title:("economic problems") OR title:("stock exchange") OR title:("securities") OR title:("insurance")))) AND NOT collection:(cia-reading-room OR eric OR ericdocs) AND NOT identifier:(CIA* OR ERIC*)'


def fetch(out_dir, limit=None):
    return archive_org.fetch_ocr_text(out_dir, limit, QUERY, even_sample=False)
