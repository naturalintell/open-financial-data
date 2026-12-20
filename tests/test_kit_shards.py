"""Unit tests for ofd.kit.shards: shard choice and prefix decoding (no network)."""

import gzip
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ofd.kit import shards


class Spread(unittest.TestCase):
    def test_takes_the_middle_of_equal_slices(self):
        self.assertEqual(shards.spread(list(range(10)), 2), [2, 7])
        self.assertEqual(shards.spread(list(range(10)), 5), [1, 3, 5, 7, 9])

    def test_all_items_when_n_covers_the_list(self):
        items = ["a", "b", "c"]
        out = shards.spread(items, 3)
        self.assertEqual(out, items)
        self.assertIsNot(out, items)
        self.assertEqual(shards.spread(items, 10), items)

    def test_three_of_many(self):
        self.assertEqual(shards.spread(list(range(300)), 3)[1], 150)


class DecodePrefix(unittest.TestCase):
    def test_gzip_prefix_cut_at_last_whole_line(self):
        full = gzip.compress(b'{"t": "one"}\n{"t": "two"}\n{"t": "three"}\n')
        # a truncated download: the gzip stream is cut and the last line is incomplete
        out = shards.decode_prefix(full[: len(full) - 8], "gz")
        self.assertTrue(out.endswith(b"\n"))
        self.assertTrue(out.startswith(b'{"t": "one"}\n'))
        self.assertNotIn(b"three", out.split(b"\n")[-1])

    def test_whole_gzip_keeps_every_line(self):
        data = b"a\nb\nc\n"
        self.assertEqual(shards.decode_prefix(gzip.compress(data), "gz"), data)

    def test_undecodable_gzip_gives_empty(self):
        self.assertEqual(shards.decode_prefix(b"not gzip at all", "gz"), b"")

    def test_no_newline_gives_empty(self):
        self.assertEqual(shards.decode_prefix(gzip.compress(b"no newline"), "gz"), b"")

    def test_zst_without_the_command_is_none(self):
        with mock.patch.object(shards.shutil, "which", return_value=None):
            self.assertIsNone(shards.decode_prefix(b"\x28\xb5\x2f\xfd", "zst"))


class Names(unittest.TestCase):
    def test_local_name(self):
        self.assertEqual(shards.local_name("https://host.org/a/b c/d.json.gz"), "host.org_a_b_c_d.json.gz")
        long_name = shards.local_name("https://h.org/" + "x" * 200)
        self.assertEqual(len(long_name), 90)


class SampleAndDownload(unittest.TestCase):
    def test_sample_writes_decoded_prefixes(self):
        payloads = {"https://h.org/%d.json.gz" % i: gzip.compress(b'{"i": %d}\n{"i": %d}\n' % (i, i)) for i in range(4)}

        class R:
            def __init__(self, content):
                self.content = content

        def fake_get(url, **kw):
            self.assertEqual(kw["max_bytes"], shards.PREFIX_BYTES)
            return R(payloads[url])

        with tempfile.TemporaryDirectory() as d, mock.patch.object(shards.http, "get", fake_get):
            files, docs, notes = shards.sample_shards(sorted(payloads), 2, "gz", d)
            self.assertEqual(len(files), 2)
            self.assertEqual(docs, 4)
            self.assertEqual(notes, [])
            self.assertTrue(all(f.endswith(".jsonl") for f in files))
            self.assertEqual(Path(files[0]).read_bytes(), b'{"i": 1}\n{"i": 1}\n')

    def test_sample_keeps_raw_prefix_without_decoder(self):
        class R:
            content = b"raw"

        with tempfile.TemporaryDirectory() as d, mock.patch.object(shards.http, "get", return_value=R()):
            with mock.patch.object(shards.shutil, "which", return_value=None):
                files, docs, notes = shards.sample_shards(["https://h.org/a.zst"], 1, "zst", d)
            self.assertTrue(files[0].endswith(".prefix"))
            self.assertEqual(docs, 0)
            self.assertIn("no zstd binary", notes[0])

    def test_download_skips_existing_and_writes_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "h.org").mkdir()
            (Path(d) / "h.org" / "a.gz").write_bytes(b"x")
            with mock.patch.object(shards.http, "download") as dl:
                got = shards.download_shards(["https://h.org/a.gz", "https://h.org/b.gz"], d, [{"url": "x"}])
            self.assertEqual(got, [str(Path(d) / "h.org" / "b.gz")])
            dl.assert_called_once_with("https://h.org/b.gz", Path(d) / "h.org" / "b.gz", timeout=600)
            self.assertEqual((Path(d) / "manifest.json").read_text(), '[{"url": "x"}]')


if __name__ == "__main__":
    unittest.main()
