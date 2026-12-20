"""Unit tests for ofd.kit.opus, with HTTP replaced by fixtures."""

import gzip
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd import http
from ofd.kit import opus

TEXT = "".join("sentence %d\n" % i for i in range(1000)).encode()


class Decode(unittest.TestCase):
    def test_cut_gzip_decodes_to_complete_lines(self):
        gz = gzip.compress(TEXT)
        lines = opus.decode_head(gz[: len(gz) // 2])
        self.assertTrue(0 < len(lines) < 1000)
        self.assertEqual(lines[0], "sentence 0")
        self.assertTrue(all(line.startswith("sentence ") for line in lines[:-1]))

    def test_whole_gzip(self):
        self.assertEqual(len(opus.decode_head(gzip.compress(TEXT))), 1000)


class Fetch(unittest.TestCase):
    URL = "https://example.org/mono/%s.txt.gz"

    def test_sample_writes_first_lines_of_each_language(self):
        tmp = Path(tempfile.mkdtemp())
        resp = mock.Mock(content=gzip.compress(TEXT))
        with mock.patch.object(opus.http, "get", return_value=resp) as m:
            res = opus.fetch_mono(tmp, 10, self.URL, ["en", "de", "fr", "es"])
        self.assertEqual(res["records"], 10)
        self.assertEqual([c.args[0] for c in m.call_args_list], [self.URL % x for x in ("en", "de", "fr")])
        self.assertEqual((tmp / "en.sample.txt").read_text().count("\n"), 4)
        self.assertEqual((tmp / "fr.sample.txt").read_text().count("\n"), 2)

    def test_full_run_reports_missing_and_skips_existing(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "en.txt.gz").write_bytes(b"x")

        def fake(url, dest, **kw):
            if "/mt." in url:
                raise http.FetchError("gone", 404, url)
            Path(dest).write_bytes(b"gz")

        with mock.patch.object(opus.http, "download", side_effect=fake):
            res = opus.fetch_mono(tmp, None, self.URL, ["en", "de", "mt"])
        self.assertEqual(res["records"], 1)
        self.assertEqual(res["files"], [str(tmp / "de.txt.gz")])
        self.assertIn("['mt']", res["notes"])


if __name__ == "__main__":
    unittest.main()
