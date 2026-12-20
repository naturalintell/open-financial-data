"""Unit tests for ofd.kit.archive_org: search paging, sampling, URLs and CDX rows, with HTTP replaced by fixtures."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd import http
from ofd.kit import archive_org

PAGE1 = {"response": {"numFound": 3, "docs": [{"identifier": "id1", "title": "One"}, {"identifier": "id2", "title": "Two"}]}}
PAGE2 = {"response": {"numFound": 3, "docs": [{"identifier": "id3", "title": "Three"}]}}


class Pure(unittest.TestCase):
    def test_search_params(self):
        p = archive_org.search_params("mediatype:texts", 2)
        self.assertEqual(p["q"], "mediatype:texts")
        self.assertEqual((p["page"], p["rows"], p["output"], p["sort[]"]), (2, 1000, "json", "date asc"))
        self.assertEqual(p["fl[]"], archive_org.FIELDS)

    def test_search_params_custom_sort_and_fields(self):
        p = archive_org.search_params("q", fields=["identifier", "year"], sort="identifier asc")
        self.assertEqual((p["sort[]"], p["fl[]"]), ("identifier asc", ["identifier", "year"]))

    def test_djvu_url(self):
        self.assertEqual(archive_org.djvu_url("abc"), "https://archive.org/download/abc/abc_djvu.txt")

    def test_pick_even_and_stride(self):
        docs = list(range(10))
        self.assertEqual(archive_org.pick_even(docs, 5), [0, 2, 4, 6, 8])
        self.assertEqual(archive_org.pick_even(docs, 50), docs)
        self.assertEqual(archive_org.pick_stride(docs, 3), [0, 3, 6])
        self.assertEqual(archive_org.pick_stride(docs, 50), docs)
        self.assertEqual(archive_org.pick_even([], 3), [])

    def test_cdx_and_wayback(self):
        rows = [["timestamp", "original"], ["2020", "http://a/b"], ["2021", "http://a/c"]]
        self.assertEqual(archive_org.parse_cdx(rows), [["2020", "http://a/b"], ["2021", "http://a/c"]])
        self.assertEqual(archive_org.wayback_url("20200101", "http://a/b"), "https://web.archive.org/web/20200101id_/http://a/b")


class Network(unittest.TestCase):
    def test_search_follows_pages(self):
        pages = iter([PAGE1, PAGE2])
        seen = []

        def fake(url, params=None, **kw):
            seen.append(params["page"])
            return next(pages)

        with mock.patch.object(archive_org.http, "get_json", side_effect=fake):
            docs = archive_org.search("q")
        self.assertEqual([d["identifier"] for d in docs], ["id1", "id2", "id3"])
        self.assertEqual(seen, [1, 2])

    def test_cdx_rows_drops_header(self):
        with mock.patch.object(archive_org.http, "get_json", return_value=[["original", "timestamp"], ["u", "1"]]) as m:
            rows = archive_org.cdx_rows("host/*", "original,timestamp", timeout=180)
        self.assertEqual(rows, [["u", "1"]])
        args, kw = m.call_args
        self.assertEqual(args[0], archive_org.CDX)
        self.assertEqual(kw["params"]["url"], "host/*")
        self.assertEqual(kw["params"]["filter"], "statuscode:200")
        self.assertEqual(kw["timeout"], 180)

    def test_fetch_ocr_text_skips_missing_and_caps_sample(self):
        tmp = Path(tempfile.mkdtemp())
        downloads = []

        def fake_download(url, dest, max_bytes=None, **kw):
            downloads.append((url, max_bytes))
            if "id2" in url:
                raise http.FetchError("nope", 404, url)
            Path(dest).write_text("ocr " + url)

        with mock.patch.object(archive_org, "search", return_value=PAGE1["response"]["docs"] + PAGE2["response"]["docs"]):  # noqa: SIM117
            with mock.patch.object(archive_org.http, "download", side_effect=fake_download):
                res = archive_org.fetch_ocr_text(tmp, 3, "q")
        self.assertEqual(res["records"], 2)
        self.assertEqual(res["notes"].split(" bytes")[0].split(", ")[0], "2 of 3 matching items")
        self.assertTrue(all(cap == 2_000_000 for _, cap in downloads))
        self.assertEqual(len(json.loads((tmp / "index.jsonl").read_text().splitlines()[0])), 2)
        self.assertTrue((tmp / "text" / "id1.txt").exists())
        self.assertFalse((tmp / "text" / "id2.txt").exists())

    def test_fetch_ocr_text_reraises_other_errors(self):
        tmp = Path(tempfile.mkdtemp())
        with mock.patch.object(archive_org, "search", return_value=[{"identifier": "x"}]):  # noqa: SIM117
            with mock.patch.object(archive_org.http, "download", side_effect=http.FetchError("boom", 500, "u")):
                with self.assertRaises(http.FetchError):
                    archive_org.fetch_ocr_text(tmp, None, "q")

    def test_skip_status_is_configurable(self):
        tmp = Path(tempfile.mkdtemp())
        err = http.FetchError("auth", 401, "u")
        with mock.patch.object(archive_org, "search", return_value=[{"identifier": "x"}]):  # noqa: SIM117
            with mock.patch.object(archive_org.http, "download", side_effect=err):
                with self.assertRaises(http.FetchError):
                    archive_org.fetch_ocr_text(tmp, None, "q", skip_status=(403, 404))
                res = archive_org.fetch_ocr_text(tmp, None, "q")
        self.assertEqual(res["records"], 0)


if __name__ == "__main__":
    unittest.main()
