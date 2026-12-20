"""Unit tests for ofd.kit.ckan: record slimming, paging arithmetic and the crawl loop against a faked ``http``."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd import http
from ofd.kit import ckan

PACKAGE = {
    "id": "p1",
    "name": "budget-2024",
    "title": "Budget 2024",
    "notes": "n" * 5000,
    "organization": {"title": "Treasury", "name": "treasury"},
    "tags": [{"name": "t%d" % i} for i in range(50)],
    "license_id": "cc-by",
    "license_title": "CC BY",
    "metadata_created": "2024-01-01",
    "metadata_modified": "2024-02-01",
    "num_resources": 30,
    "resources": [
        {"name": "r%d" % i, "format": "CSV", "url": "u%d" % i, "size": i, "datastore_active": False, "extra": 1} for i in range(30)
    ],
}


class Slim(unittest.TestCase):
    def test_truncation_and_fields(self):
        s = ckan.slim(PACKAGE, "https://portal")
        self.assertEqual(len(s["notes"]), 4000)
        self.assertEqual(len(s["tags"]), 40)
        self.assertEqual(len(s["resources"]), 25)
        self.assertNotIn("extra", s["resources"][0])
        self.assertEqual(s["organization"], "Treasury")
        self.assertEqual(s["url"], "https://portal/dataset/budget-2024")

    def test_missing_parts(self):
        s = ckan.slim({"id": "x", "name": "n"}, "b")
        self.assertEqual((s["notes"], s["tags"], s["resources"], s["organization"]), ("", [], [], None))

    def test_organization_falls_back_to_name(self):
        self.assertEqual(ckan.slim({"organization": {"name": "o"}}, "b")["organization"], "o")


class Arithmetic(unittest.TestCase):
    def test_search_url(self):
        self.assertEqual(ckan.search_url("https://data.gov.au/data"), "https://data.gov.au/data/api/3/action/package_search")

    def test_per_term_budget(self):
        self.assertIsNone(ckan.per_term_budget(None, 4, 5))
        self.assertEqual(ckan.per_term_budget(100, 4, 5), 25)
        self.assertEqual(ckan.per_term_budget(8, 4, 5), 5)
        self.assertEqual(ckan.per_term_budget(10, 20, 3), 3)

    def test_page_rows(self):
        self.assertEqual(ckan.page_rows(None, 0), 500)
        self.assertEqual(ckan.page_rows(30, 10), 20)
        self.assertEqual(ckan.page_rows(1000, 0), 500)

    def test_is_last_page(self):
        self.assertTrue(ckan.is_last_page([], 0, 100, 0, None))
        self.assertTrue(ckan.is_last_page([1], 100, 100, 100, None))
        self.assertTrue(ckan.is_last_page([1], 10000, 50000, 10000, None))  # the Solr window caps paging
        self.assertTrue(ckan.is_last_page([1], 5, 100, 5, 5))
        self.assertFalse(ckan.is_last_page([1], 5, 100, 5, None))


def _result(items, count):
    return {"result": {"count": count, "results": items}}


class Crawl(unittest.TestCase):
    def test_search_pages_follows_start(self):
        calls = []

        def fake(url, params=None, **kw):
            calls.append(dict(params))
            return (
                _result([{"id": str(params["start"] + i)} for i in range(params["rows"])][:2], 3)
                if params["start"] == 0
                else _result([{"id": "2"}], 3)
            )

        with mock.patch.object(http, "get_json", side_effect=fake):
            pages = list(ckan.search_pages("api", "bank", None, page=2))
        self.assertEqual([len(items) for _, items in pages], [2, 1])
        self.assertEqual([c["start"] for c in calls], [0, 2])
        self.assertEqual(calls[0]["sort"], ckan.SORT)
        self.assertEqual(calls[0]["q"], "bank")

    def test_search_pages_without_sort(self):
        with mock.patch.object(http, "get_json", return_value=_result([], 0)) as g:
            list(ckan.search_pages("api", "x", 3, sort=None))
        self.assertNotIn("sort", g.call_args[1]["params"])
        self.assertEqual(g.call_args[1]["params"]["rows"], 3)

    def test_crawl_dedupes_across_terms(self):
        def fake(url, params=None, **kw):
            return _result([{"id": "a", "name": "a"}, {"id": params["q"], "name": params["q"]}], 2)

        with tempfile.TemporaryDirectory() as d, mock.patch.object(http, "get_json", side_effect=fake):
            out = ckan.crawl_catalogue(d, None, "https://p", ["x", "y"])
            lines = [json.loads(line) for line in Path(out["files"][0]).read_text().splitlines()]
        self.assertEqual(out["records"], 3)
        self.assertEqual([r["id"] for r in lines], ["a", "x", "y"])
        self.assertEqual(lines[0]["matched_term"], "x")
        self.assertIn('"x": 2', out["notes"])

    def test_crawl_sample_stops_at_limit(self):
        n = [0]

        def fake(url, params=None, **kw):
            n[0] += 1
            return _result([{"id": "%d-%d" % (n[0], i), "name": "n"} for i in range(5)], 5)

        with tempfile.TemporaryDirectory() as d, mock.patch.object(http, "get_json", side_effect=fake):
            out = ckan.crawl_catalogue(d, 8, "https://p", ["a", "b", "c", "d"])
        self.assertEqual(out["records"], 10)  # per-term budget 5, stops after the term that reaches 8
        self.assertEqual(n[0], 2)


if __name__ == "__main__":
    unittest.main()
