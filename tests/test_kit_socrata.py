"""Unit tests for ofd.kit.socrata: pure helpers plus the paging loops against a faked ``http``."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd import http
from ofd.kit import socrata


class PureHelpers(unittest.TestCase):
    def test_resource_url(self):
        self.assertEqual(socrata.resource_url("data.ct.gov", "5mzw-sjtu"), "https://data.ct.gov/resource/5mzw-sjtu.json")
        self.assertEqual(socrata.resource_url("data.ct.gov", "5mzw-sjtu", "csv"), "https://data.ct.gov/resource/5mzw-sjtu.csv")

    def test_next_size(self):
        self.assertEqual(socrata.next_size(50000, None, 150000), 50000)
        self.assertEqual(socrata.next_size(50000, 120000, 100000), 20000)
        self.assertEqual(socrata.next_size(50000, 100, 0), 100)
        self.assertEqual(socrata.next_size(50000, 100, 100), 0)

    def test_offset_params(self):
        self.assertEqual(socrata.offset_params(100, 50), {"$order": ":id", "$limit": 50, "$offset": 100})

    def test_quote(self):
        self.assertEqual(socrata.quote("O'Brien"), "'O''Brien'")
        self.assertEqual(socrata.quote(12), "'12'")

    def test_keyset_params(self):
        self.assertEqual(socrata.keyset_params("pin", 10), {"$order": "pin", "$limit": 10})
        self.assertEqual(socrata.keyset_params("pin", 10, "0001"), {"$order": "pin", "$limit": 10, "$where": "pin > '0001'"})
        self.assertEqual(socrata.keyset_params("k", 5, "a'b")["$where"], "k > 'a''b'")

    def test_trim_key_group(self):
        rows = [{"k": "a"}, {"k": "b"}, {"k": "b"}, {"k": "c"}, {"k": "c"}]
        self.assertEqual(socrata.trim_key_group(rows, "k"), [{"k": "a"}, {"k": "b"}, {"k": "b"}])

    def test_trim_key_group_single_value_page(self):
        with self.assertRaises(http.FetchError):
            socrata.trim_key_group([{"k": "a"}, {"k": "a"}], "k")

    def test_jsonl_text(self):
        self.assertEqual(socrata.jsonl_text([{"a": 1}, {"b": "é"}]), '{"a": 1}\n{"b": "é"}\n')
        self.assertEqual(socrata.jsonl_text([]), "")

    def test_csv_data_rows_handles_quoted_newlines(self):
        text = 'id,note\n1,"two\nlines"\n2,x\n'
        self.assertEqual(socrata.csv_data_rows(text), 2)
        self.assertEqual(socrata.csv_data_rows(""), 0)
        self.assertEqual(socrata.csv_data_rows("id,note\n"), 0)

    def test_file_counters(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.csv"
            p.write_text('id,note\n1,"two\nlines"\n2,x\n', encoding="utf-8")
            self.assertEqual(socrata.csv_file_data_rows(p), 2)
            self.assertEqual(socrata.count_lines(p), 4)

    def test_write_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "page.jsonl"
            socrata.write_atomic(dest, "x\n")
            self.assertEqual(dest.read_text(), "x\n")
            self.assertFalse(dest.with_suffix(".part").exists())


class Paging(unittest.TestCase):
    def test_count_rows(self):
        with mock.patch.object(http, "get_json", return_value=[{"count": "42"}]) as g:
            self.assertEqual(socrata.count_rows("h", "abcd-1234", 180), 42)
        self.assertEqual(g.call_args[0][0], "https://h/resource/abcd-1234.json")
        self.assertEqual(g.call_args[1]["params"], {"$select": "count(*)"})

    def test_offset_pages_stop_on_short_page_and_resume(self):
        pages = {0: [{"i": 1}, {"i": 2}], 2: [{"i": 3}]}

        def fake(url, params=None, **kw):
            return pages[params["$offset"]]

        with tempfile.TemporaryDirectory() as d, mock.patch.object(http, "get_json", side_effect=fake) as g:
            out = Path(d)
            files, total = socrata.fetch_jsonl_pages(out, "t", "u", None, page=2)
            self.assertEqual(total, 3)
            self.assertEqual([Path(f).name for f in files], ["t__000000000.jsonl", "t__000000002.jsonl"])
            self.assertEqual(g.call_count, 2)
            # second run reads the files from disk and only asks for the final short page again
            files2, total2 = socrata.fetch_jsonl_pages(out, "t", "u", None, page=2)
            self.assertEqual(total2, 3)
            self.assertEqual(g.call_count, 2)
            self.assertEqual(files2, files)

    def test_offset_pages_sample_mode_is_one_request(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(http, "get_json", return_value=[{"i": 1}] * 5) as g:
            files, total = socrata.fetch_jsonl_pages(Path(d), "t", "u", 5, page=50000)
        self.assertEqual((len(files), total, g.call_count), (1, 5, 1))
        self.assertEqual(g.call_args[1]["params"], {"$order": ":id", "$limit": 5, "$offset": 0})

    def test_keyset_pages_cut_key_groups_and_mark_done(self):
        calls = []
        responses = [
            [{"k": "a"}, {"k": "b"}, {"k": "b"}],  # full page of 3: trailing group "b" is cut back to the group boundary
            [{"k": "b"}, {"k": "b"}, {"k": "c"}],  # full again: the trailing "c" is cut, "b" rows kept
            [{"k": "d"}],  # short page: last one
        ]

        def fake(url, params=None, **kw):
            calls.append(dict(params))
            return responses[len(calls) - 1]

        with tempfile.TemporaryDirectory() as d, mock.patch.object(http, "get_json", side_effect=fake):
            out = Path(d)
            files, total = socrata.fetch_jsonl_keyset(out, "t", "u", "k", None, page=3)
            self.assertEqual(total, 1 + 2 + 1)
            self.assertEqual(len(files), 3)
            self.assertTrue((out / "t.done").exists())
        self.assertNotIn("$where", calls[0])
        self.assertEqual(calls[1]["$where"], "k > 'a'")
        self.assertEqual(calls[2]["$where"], "k > 'b'")  # cursor = last key kept from page 2

    def test_keyset_resume_reads_cursor_from_last_file(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(http, "get_json", return_value=[]) as g:
            out = Path(d)
            (out / "t__p0000000.jsonl").write_text(json.dumps({"k": "x'y"}) + "\n")
            files, total = socrata.fetch_jsonl_keyset(out, "t", "u", "k", None, page=10)
            self.assertEqual((len(files), total), (1, 1))
            self.assertEqual(g.call_args[1]["params"]["$where"], "k > 'x''y'")

    def test_keyset_done_marker_short_circuits(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(http, "get_json") as g:
            out = Path(d)
            (out / "t__p0000000.jsonl").write_text("{}\n{}\n")
            (out / "t.done").write_text("")
            _files, total = socrata.fetch_jsonl_keyset(out, "t", "u", "k", None)
            self.assertEqual(total, 2)
            g.assert_not_called()


if __name__ == "__main__":
    unittest.main()
