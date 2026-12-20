"""Unit tests for ofd.kit.uspto: listing parsing, download URLs, zip-head inflation and sample cutting."""

import io
import unittest
import zipfile

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd.kit import uspto


class Listing(unittest.TestCase):
    def test_file_records(self):
        data = {"bulkDataProductBag": [{"productFileBag": {"fileDataBag": [{"fileName": "a.zip"}]}}]}
        self.assertEqual(uspto.file_records(data), [{"fileName": "a.zip"}])
        self.assertEqual(uspto.file_records({}), [])
        self.assertEqual(uspto.file_records({"bulkDataProductBag": [{}]}), [])

    def test_download_uri(self):
        self.assertEqual(uspto.download_uri("P", {"fileDownloadURI": "https://x/y", "fileName": "a"}), "https://x/y")
        self.assertEqual(uspto.download_uri("P", {"fileName": "a.zip"}), uspto.API + "files/P/a.zip")


def _zip_bytes(name, payload, method):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", method) as z:
        z.writestr(name, payload)
    return buf.getvalue()


class Inflate(unittest.TestCase):
    PAYLOAD = b"".join(b"<rec>%d</rec>\n" % i for i in range(200))

    def test_deflated_member_truncated_mid_stream(self):
        blob = _zip_bytes("data.xml", self.PAYLOAD, zipfile.ZIP_DEFLATED)
        name, raw = uspto.inflate_head(blob[: len(blob) // 2])
        self.assertEqual(name, "data.xml")
        self.assertTrue(raw and self.PAYLOAD.startswith(raw))

    def test_stored_member(self):
        blob = _zip_bytes("d.txt", b"abc\ndef\n", zipfile.ZIP_STORED)
        name, raw = uspto.inflate_head(blob)
        self.assertEqual((name, raw[:8]), ("d.txt", b"abc\ndef\n"))

    def test_not_a_zip_passes_through(self):
        self.assertEqual(uspto.inflate_head(b"plain\ntext"), (None, b"plain\ntext"))


class Cut(unittest.TestCase):
    def test_lines(self):
        self.assertEqual(uspto.cut_sample(b"a\nb\nc", None), (b"a\nb", 1))
        self.assertEqual(uspto.cut_sample(b"abc", None), (b"abc", 0))

    def test_record_marks(self):
        raw = b"<r>1</r><r>2</r><r>3</r"
        self.assertEqual(uspto.cut_sample(raw, b"<r>"), (b"<r>1</r><r>2</r>", 2))

    def test_single_partial_record_is_kept(self):
        self.assertEqual(uspto.cut_sample(b"<r>1", b"<r>"), (b"<r>1", 1))


if __name__ == "__main__":
    unittest.main()
