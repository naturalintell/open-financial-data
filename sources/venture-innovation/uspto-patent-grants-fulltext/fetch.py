"""Fetch uspto-patent-grants-fulltext: patent grant full text (No Images) from the USPTO Open Data Portal (ODP) Bulk Data API.

Weekly concatenated XML of every US patent grant: bibliographic front page, abstract, claims, full description, citations, CPC/IPC, inventors, assignees, with tables, math and chemical markup. PTGRXML covers 2002 to date in the modern XML DTDs, PTGRAPS the APS text of 1976-2001.

Products (ODP bulk-data product identifiers): PTGRXML, PTGRAPS.

API (verified live without a key: api.uspto.gov answers 401/403, so the request shape below follows the
official docs https://data.uspto.gov/apis/bulk-data/product and the MIT-licensed client pyUSPTO):
  GET https://api.uspto.gov/api/v1/datasets/products/{productIdentifier}?includeFiles=true&offset=&limit=
        header X-API-KEY  ->  bulkDataProductBag[0].productFileBag.fileDataBag[] with fileName, fileSize,
        fileDataFromDate, fileDataToDate, fileDownloadURI
  GET fileDownloadURI (same header) streams the file.

Needs USPTO_API_KEY in .env: ODP issues keys only to USPTO.gov accounts verified through ID.me.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest file of PTGRXML; the first ~N records of its first zip member are
                read from the head of the stream and saved as PTGRXML_head.<ext>
  limit=None -> every file of every product above, saved as-is under <product>/ (resumable: files that
                already exist are skipped)
"""

from ofd.kit import uspto

PRODUCTS = ["PTGRXML", "PTGRAPS"]
SAMPLE_PRODUCT = "PTGRXML"
RECORD_MARK = b"<us-patent-grant"
BYTES_PER_RECORD = 14000
KEY_HELP = (
    "Free key: sign in at https://data.uspto.gov with a USPTO.gov account, verify it with ID.me, "
    "then open Manage API Key (https://data.uspto.gov/apikey). Add USPTO_API_KEY=... to .env."
)


def fetch(out_dir, limit=None):
    return uspto.fetch(out_dir, limit, PRODUCTS, SAMPLE_PRODUCT, KEY_HELP, RECORD_MARK, BYTES_PER_RECORD)
