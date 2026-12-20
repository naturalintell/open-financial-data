"""Unit tests for ofd.kit.oai_pmh: OAI-PMH paging and full-text link selection, with HTTP replaced by fixtures."""

import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd.kit import oai_pmh

PATTERN = re.compile(r"https://repo\.example/bitstream/[^<\s\"']+\.(?:pdf\.txt|pdf)")

PAGE_A = """<OAI-PMH><ListRecords>
<record><md>https://repo.example/bitstream/1/a.pdf and https://repo.example/bitstream/1/a.pdf.txt</md></record>
<record><md>no files here</md></record>
<resumptionToken cursor="0">TOKEN-2</resumptionToken></ListRecords></OAI-PMH>"""
PAGE_B = """<OAI-PMH><ListRecords>
<record><md>https://repo.example/bitstream/2/b.pdf?x=1&amp;y=2.pdf</md></record>
</ListRecords></OAI-PMH>"""
NO_MATCH = '<OAI-PMH><error code="noRecordsMatch">none</error></OAI-PMH>'
BAD = '<OAI-PMH><error code="badArgument">bad</error></OAI-PMH>'


class Pure(unittest.TestCase):
    def test_resumption_token(self):
        self.assertEqual(oai_pmh.resumption_token(PAGE_A), "TOKEN-2")
        self.assertIsNone(oai_pmh.resumption_token(PAGE_B))

    def test_is_empty_result(self):
        self.assertTrue(oai_pmh.is_empty_result(NO_MATCH))
        self.assertFalse(oai_pmh.is_empty_result(BAD))
        self.assertFalse(oai_pmh.is_empty_result(PAGE_A))

    def test_fulltext_urls_prefers_text_extraction_and_dedupes(self):
        seen = set()
        rec = PAGE_A.split("<record>")[1]
        urls = oai_pmh.fulltext_urls(rec, PATTERN, seen)
        self.assertEqual(urls, ["https://repo.example/bitstream/1/a.pdf.txt", "https://repo.example/bitstream/1/a.pdf"])
        self.assertEqual(oai_pmh.fulltext_urls(rec, PATTERN, seen), [])

    def test_fulltext_name(self):
        self.assertEqual(oai_pmh.fulltext_name("https://repo.example/bitstream/1/a b.pdf"), "1_a_b.pdf")
        self.assertEqual(len(oai_pmh.fulltext_name("https://repo.example/bitstream/" + "x" * 300)), 150)


class Network(unittest.TestCase):
    def test_harvest_pages_and_resumes(self):
        tmp = Path(tempfile.mkdtemp())
        answers = iter([PAGE_A, PAGE_B])
        calls = []

        def fake(url, params=None, **kw):
            calls.append(params)
            return next(answers)

        with mock.patch.object(oai_pmh.http, "get_text", side_effect=fake):
            records, pages = oai_pmh.harvest(tmp, "https://repo.example/oai", "xoai")
        self.assertEqual((records, pages), (3, 2))
        self.assertEqual(calls[0], {"verb": "ListRecords", "metadataPrefix": "xoai"})
        self.assertEqual(calls[1], {"verb": "ListRecords", "resumptionToken": "TOKEN-2"})
        self.assertEqual((tmp / "oai" / "token.txt").read_text(), "DONE")
        self.assertTrue((tmp / "oai" / "page-0001.xml").exists())
        with mock.patch.object(oai_pmh.http, "get_text", side_effect=AssertionError("must not request")):
            self.assertEqual(oai_pmh.harvest(tmp, "https://repo.example/oai", "xoai"), (0, 2))

    def test_harvest_limit_and_sets(self):
        tmp = Path(tempfile.mkdtemp())
        calls = []

        def fake(url, params=None, **kw):
            calls.append(params)
            return PAGE_B

        with mock.patch.object(oai_pmh.http, "get_text", side_effect=fake):
            records, pages = oai_pmh.harvest(tmp, "u", "oai_dc", limit=1, sets=["ddc:330", "ddc:340"])
        self.assertEqual((records, pages), (1, 1))
        self.assertEqual(calls, [{"verb": "ListRecords", "metadataPrefix": "oai_dc", "set": "ddc:330"}])
        self.assertTrue((tmp / "oai" / "token-ddc_330.txt").exists())

    def test_harvest_error_handling(self):
        tmp = Path(tempfile.mkdtemp())
        with mock.patch.object(oai_pmh.http, "get_text", return_value=NO_MATCH):
            self.assertEqual(oai_pmh.harvest(tmp, "u", "p"), (0, 0))
        with mock.patch.object(oai_pmh.http, "get_text", return_value=BAD), self.assertRaises(oai_pmh.http.FetchError):
            oai_pmh.harvest(Path(tempfile.mkdtemp()), "u", "p")

    def test_download_fulltext(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "oai").mkdir()
        (tmp / "oai" / "page-0000.xml").write_text(PAGE_A)
        (tmp / "oai" / "page-0001.xml").write_text(PAGE_B.replace("?x=1&amp;y=2.pdf", ""))
        got = []

        def fake_download(url, dest, **kw):
            got.append(url)
            Path(dest).write_text("x")

        with mock.patch.object(oai_pmh.http, "download", side_effect=fake_download):  # noqa: SIM117
            with mock.patch.object(oai_pmh.http, "content_length", return_value=10):
                n = oai_pmh.download_fulltext(tmp, PATTERN)
        self.assertEqual(n, 2)
        self.assertEqual(got, ["https://repo.example/bitstream/1/a.pdf.txt", "https://repo.example/bitstream/2/b.pdf"])

    def test_download_fulltext_filter_and_limit(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "oai").mkdir()
        (tmp / "oai" / "page-0000.xml").write_text(PAGE_A)
        with mock.patch.object(oai_pmh.http, "download", side_effect=AssertionError("filtered out")):
            self.assertEqual(oai_pmh.download_fulltext(tmp, PATTERN, record_filter=re.compile("zzz")), 0)

    def test_oversize_pdf_is_skipped(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "oai").mkdir()
        (tmp / "oai" / "page-0000.xml").write_text(PAGE_B.replace("?x=1&amp;y=2.pdf", ""))
        with mock.patch.object(oai_pmh.http, "content_length", return_value=61_000_000):  # noqa: SIM117
            with mock.patch.object(oai_pmh.http, "download", side_effect=AssertionError("too big")):
                self.assertEqual(oai_pmh.download_fulltext(tmp, PATTERN), 0)


if __name__ == "__main__":
    unittest.main()
