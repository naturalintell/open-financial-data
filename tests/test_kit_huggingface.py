"""Unit tests for ofd.kit.huggingface: pure helpers, and the listing/sampling functions against a stubbed http module."""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ofd.kit import huggingface as hf


class FakeResponse:
    def __init__(self, payload, link=""):
        self._payload = payload
        self.headers = {"link": link} if link else {}

    def json(self):
        return self._payload


class PureHelpers(unittest.TestCase):
    def test_safe_name(self):
        self.assertEqual(hf.safe_name("org/name"), "org__name")
        self.assertEqual(hf.safe_name("plain"), "plain")

    def test_urls(self):
        self.assertEqual(hf.tree_url("a/b"), "https://huggingface.co/api/datasets/a/b/tree/main")
        self.assertEqual(hf.tree_url("a/b", ""), "https://huggingface.co/api/datasets/a/b/tree/main/")
        self.assertEqual(hf.tree_url("a/b", "data/x"), "https://huggingface.co/api/datasets/a/b/tree/main/data/x")
        self.assertEqual(hf.resolve_url("a/b", "data/x.parquet"), "https://huggingface.co/datasets/a/b/resolve/main/data/x.parquet")

    def test_next_link(self):
        header = '<https://huggingface.co/api/x?cursor=abc>; rel="next", <https://huggingface.co/api/x>; rel="first"'
        self.assertEqual(hf.next_link(header), "https://huggingface.co/api/x?cursor=abc")
        self.assertIsNone(hf.next_link('<https://huggingface.co/api/x>; rel="first"'))
        self.assertIsNone(hf.next_link(""))
        self.assertIsNone(hf.next_link(None))

    def test_only_files(self):
        entries = [{"type": "directory", "path": "data"}, {"type": "file", "path": "README.md"}, {"path": "no-type"}]
        self.assertEqual(hf.only_files(entries), [{"type": "file", "path": "README.md"}])

    def test_shard_entries(self):
        entries = [
            {"type": "file", "path": "data/a.parquet", "size": 10},
            {"type": "file", "path": "alto/b.parquet", "size": 20},
            {"type": "file", "path": "data/c.txt", "size": 1},
            {"type": "directory", "path": "data/d.parquet"},
            {"type": "file", "path": "data/e.parquet"},
        ]
        out = hf.shard_entries(entries, "o/r", re.compile("^data/.*\\.parquet$"))
        self.assertEqual([m["path"] for m in out], ["data/a.parquet", "data/e.parquet"])
        self.assertEqual(out[0], {"dataset": "o/r", "path": "data/a.parquet", "bytes": 10, "url": hf.resolve_url("o/r", "data/a.parquet")})
        self.assertIsNone(out[1]["bytes"])

    def test_evenly_spaced_offsets(self):
        self.assertEqual(hf.evenly_spaced_offsets(1000, 4), [0, 250, 500, 750])
        # never past the last full page
        self.assertEqual(hf.evenly_spaced_offsets(150, 3), [0, 50, 50])
        self.assertEqual(hf.evenly_spaced_offsets(50, 2), [0, 0])
        self.assertEqual(hf.evenly_spaced_offsets(1000, 1), [0])

    def test_cap_text_fields(self):
        row = {"text": "abcdef", "n": 7, "short": "ab", "none": None}
        self.assertIs(hf.cap_text_fields(row, 3), row)
        self.assertEqual(row, {"text": "abc", "n": 7, "short": "ab", "none": None})

    def test_cut_at_last_newline(self):
        self.assertEqual(hf.cut_at_last_newline(b'{"a":1}\n{"a":2}\n{"a"'), b'{"a":1}\n{"a":2}\n')
        self.assertEqual(hf.cut_at_last_newline(b"no newline"), b"")
        self.assertEqual(hf.cut_at_last_newline(b"x\n"), b"x\n")

    def test_rows_csv_text(self):
        rows = [{"a": 1, "b": None, "c": 0.123456}, {"a": 2, "b": "x,y", "c": 2}]
        self.assertEqual(hf.rows_csv_text(["a", "b", "c"], rows), 'a,b,c\n1,,0.123456\n2,"x,y",2\n')
        self.assertEqual(hf.rows_csv_text(["a", "b", "c"], rows, ndigits=2), 'a,b,c\n1,,0.12\n2,"x,y",2\n')


class Listing(unittest.TestCase):
    def test_list_paged_follows_links(self):
        pages = {
            "u1": FakeResponse([{"path": "a"}], '<u2>; rel="next"'),
            "u2": FakeResponse([{"path": "b"}], '<u3>; rel="next"'),
            "u3": FakeResponse([{"path": "c"}]),
        }
        calls = []

        def fake_get(url, params=None, **kw):
            calls.append((url, params))
            return pages[url]

        with mock.patch.object(hf.http, "get", fake_get):
            self.assertEqual([e["path"] for e in hf.list_paged("u1", {"recursive": "true"})], ["a", "b", "c"])
            # parameters go with the first request only: later URLs already carry the cursor
            self.assertEqual(calls, [("u1", {"recursive": "true"}), ("u2", None), ("u3", None)])
            calls.clear()
            self.assertEqual(len(hf.list_paged("u1", max_pages=2)), 2)
            self.assertEqual(len(calls), 2)

    def test_list_files_keeps_files_only(self):
        seen = {}

        def fake_get(url, params=None, **kw):
            seen["url"], seen["params"] = url, params
            return FakeResponse([{"type": "directory", "path": "d"}, {"type": "file", "path": "d/x.parquet", "size": 5}])

        with mock.patch.object(hf.http, "get", fake_get):
            files = hf.list_files("o/r", "d", recursive=False)
        self.assertEqual(files, [{"type": "file", "path": "d/x.parquet", "size": 5}])
        self.assertEqual(seen["url"], "https://huggingface.co/api/datasets/o/r/tree/main/d")
        self.assertEqual(seen["params"], {"recursive": "false", "expand": "false"})

    def test_try_json_swallows_errors(self):
        with mock.patch.object(hf.http, "get_json", side_effect=RuntimeError("boom")):
            self.assertEqual(hf.try_json("u"), {"error": "boom"})
        with mock.patch.object(hf.http, "get_json", return_value={"ok": 1}):
            self.assertEqual(hf.try_json("u"), {"ok": 1})


class Sampling(unittest.TestCase):
    def test_sample_first_rows_caps_text(self):
        payload = {"rows": [{"row": {"text": "x" * 10, "id": 1}}, {"row": {"text": "y", "id": 2}}, {"row": {"text": "z", "id": 3}}]}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(hf.http, "get_json", return_value=payload):
            dest = Path(d) / "rows.jsonl"
            n = hf.sample_first_rows("o/r", 2, dest, text_cap=4)
            lines = [json.loads(x) for x in dest.read_text().splitlines()]
        self.assertEqual(n, 2)
        self.assertEqual(lines, [{"text": "xxxx", "id": 1}, {"text": "y", "id": 2}])

    def test_rows_to_csv_writes_viewer_rows(self):
        def fake_get_json(url, params=None, **kw):
            off = params["offset"]
            return {"features": [{"name": "a"}, {"name": "b"}], "rows": [{"row": {"a": off, "b": None}}, {"row": {"a": off + 1, "b": 0.5}}]}

        with tempfile.TemporaryDirectory() as d, mock.patch.object(hf.http, "get_json", fake_get_json):
            dest = Path(d) / "sub" / "r.csv"
            n = hf.rows_to_csv("o/r", "default", "train", dest, [0, 100], length=2)
            text = dest.read_text()
        self.assertEqual(n, 4)
        self.assertEqual(text, "a,b\n0,\n1,0.5\n100,\n101,0.5\n")

    def test_download_file_skips_existing(self):
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "f.txt"
            with mock.patch.object(hf.http, "download") as dl:
                self.assertEqual(hf.download_file("o/r", "f.txt", dest), str(dest))
                dl.assert_called_once_with("https://huggingface.co/datasets/o/r/resolve/main/f.txt", dest)
            dest.write_text("x")
            with mock.patch.object(hf.http, "download") as dl:
                hf.download_file("o/r", "f.txt", dest, max_bytes=5)
                dl.assert_not_called()
            dest.unlink()
            with mock.patch.object(hf.http, "download") as dl:
                hf.download_file("o/r", "f.txt", dest, max_bytes=5, timeout=9)
                dl.assert_called_once_with("https://huggingface.co/datasets/o/r/resolve/main/f.txt", dest, max_bytes=5, timeout=9)


if __name__ == "__main__":
    unittest.main()
