"""Unit tests for ofd.kit.govuk: search parameters and document slimming, with the HTTP calls replaced by fixtures."""

import unittest
from unittest import mock

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd.kit import govuk

SEARCH_PAGE = {
    "total": 3,
    "results": [
        {"_id": "/government/publications/a", "format": "publication", "public_timestamp": "2020-03-01T00:00:00+00:00"},
        {"_id": "/government/publications/b", "format": "publication", "public_timestamp": "2020-02-01T00:00:00+00:00"},
    ],
}

CONTENT_DOC = {
    "title": "A report",
    "description": "About things",
    "base_path": "/government/publications/a",
    "document_type": "official_statistics",
    "schema_name": "publication",
    "first_published_at": "2020-03-01T00:00:00Z",
    "public_updated_at": "2020-03-02T00:00:00Z",
    "locale": "en",
    "details": {"body": "<p>hi</p>"},
    "content_id": "not-kept",
    "links": {
        "organisations": [{"title": "HM Treasury", "base_path": "/government/organisations/hm-treasury", "content_id": "x"}],
        "taxons": [{"title": "Tax", "base_path": "/t", "links": {"big": []}}, "not-a-dict"],
        "available_translations": [{"title": "dropped"}],
    },
}


class Params(unittest.TestCase):
    def test_year_params(self):
        p = govuk.year_params({"filter_organisations": "hm-treasury"}, 2019, 500)
        self.assertEqual(p["filter_organisations"], "hm-treasury")
        self.assertEqual(p["filter_public_timestamp"], "from:2019-01-01,to:2019-12-31")
        self.assertEqual((p["count"], p["start"], p["order"]), (500, 500, "-public_timestamp"))
        self.assertEqual(p["fields"], "format,public_timestamp")

    def test_year_params_does_not_mutate_filters(self):
        f = {"filter_format": "cma_case"}
        govuk.year_params(f, 2000)
        self.assertEqual(f, {"filter_format": "cma_case"})


class Slim(unittest.TestCase):
    def test_keeps_listed_fields_and_trims_links(self):
        rec = govuk.slim_document(CONTENT_DOC)
        self.assertNotIn("content_id", rec)
        self.assertNotIn("withdrawn_notice", rec)
        self.assertEqual(rec["title"], "A report")
        self.assertEqual(rec["details"], {"body": "<p>hi</p>"})
        self.assertEqual(
            rec["links"],
            {
                "organisations": [{"title": "HM Treasury", "base_path": "/government/organisations/hm-treasury"}],
                "taxons": [{"title": "Tax", "base_path": "/t"}],
            },
        )

    def test_document_without_links(self):
        self.assertEqual(govuk.slim_document({"title": "t"}), {"title": "t", "links": {}})


class ListingAndDocuments(unittest.TestCase):
    def test_list_year_pages_until_total(self):
        pages = [SEARCH_PAGE, {"total": 3, "results": [{"_id": "/c"}]}]
        calls = []

        def fake(url, params=None, **kw):
            calls.append((url, params["start"]))
            return pages[len(calls) - 1]

        with mock.patch.object(govuk.http, "get_json", side_effect=fake):
            rows = govuk.list_year({"filter_format": "x"}, 2020)
        self.assertEqual([r["_id"] for r in rows], ["/government/publications/a", "/government/publications/b", "/c"])
        self.assertEqual(calls, [(govuk.SEARCH, 0), (govuk.SEARCH, 2)])

    def test_list_year_stops_on_empty_page(self):
        with mock.patch.object(govuk.http, "get_json", return_value={"total": 99, "results": []}):
            self.assertEqual(govuk.list_year({}, 2020), [])

    def test_get_document_requests_content_api(self):
        with mock.patch.object(govuk.http, "get_json", return_value=CONTENT_DOC) as m:
            rec = govuk.get_document("/government/publications/a")
        m.assert_called_once_with("https://www.gov.uk/api/content/government/publications/a")
        self.assertEqual(rec["base_path"], "/government/publications/a")


if __name__ == "__main__":
    unittest.main()
