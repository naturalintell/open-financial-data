"""Fetch uspto-patent-assignments: patent assignment (ownership) records from the USPTO Open Data Portal (ODP) Bulk Data API.

Every patent assignment, security interest, merger and release recorded at the USPTO since 1980: assignor, assignee, execution and recordation dates, conveyance type and the patents/applications affected. PASYR is the annual XML backfile, PASDL the daily XML. The ECORSEXC academic extract repeats the same transactions and is not fetched.

Products (ODP bulk-data product identifiers): PASYR, PASDL.

API (verified live without a key: api.uspto.gov answers 401/403, so the request shape below follows the
official docs https://data.uspto.gov/apis/bulk-data/product and the MIT-licensed client pyUSPTO):
  GET https://api.uspto.gov/api/v1/datasets/products/{productIdentifier}?includeFiles=true&offset=&limit=
        header X-API-KEY  ->  bulkDataProductBag[0].productFileBag.fileDataBag[] with fileName, fileSize,
        fileDataFromDate, fileDataToDate, fileDownloadURI
  GET fileDownloadURI (same header) streams the file.

Needs USPTO_API_KEY in .env: ODP issues keys only to USPTO.gov accounts verified through ID.me.

fetch(out_dir, limit=None)
  limit=N    -> sample mode: newest file of PASYR; the first ~N records of its first zip member are
                read from the head of the stream and saved as PASYR_head.<ext>
  limit=None -> every file of every product above, saved as-is under <product>/ (resumable: files that
                already exist are skipped)
"""

from ofd.kit import uspto

PRODUCTS = ["PASYR", "PASDL"]  # the ECORSEXC research extract (TSV/DTA) repeats the same transactions
SAMPLE_PRODUCT = "PASYR"
RECORD_MARK = b"<patent-assignment>"
BYTES_PER_RECORD = 3000
KEY_HELP = (
    "Free key: sign in at https://data.uspto.gov with a USPTO.gov account, verify it with ID.me, "
    "then open Manage API Key (https://data.uspto.gov/apikey). Add USPTO_API_KEY=... to .env."
)


def fetch(out_dir, limit=None):
    return uspto.fetch(out_dir, limit, PRODUCTS, SAMPLE_PRODUCT, KEY_HELP, RECORD_MARK, BYTES_PER_RECORD)
