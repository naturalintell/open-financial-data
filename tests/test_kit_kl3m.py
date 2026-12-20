"""Unit tests for ofd.kit.kl3m: the byte-level BPE decoder and the sample record (no network)."""

import io
import json
import unittest
from unittest import mock

from ofd.kit import kl3m


class ByteDecoder(unittest.TestCase):
    def test_is_a_bijection_over_all_bytes(self):
        table = kl3m.byte_decoder()
        self.assertEqual(len(table), 256)
        self.assertEqual(sorted(table.values()), list(range(256)))

    def test_known_symbols(self):
        table = kl3m.byte_decoder()
        self.assertEqual(table["A"], ord("A"))
        self.assertEqual(table["\u0120"], 32)  # the visible symbol for a space
        self.assertEqual(table["\u010a"], 10)  # ... and for a newline


class DecoderTests(unittest.TestCase):
    TOKENIZER = {
        "model": {"vocab": {"Hello": 0, "\u0120world": 1, "\u010a": 2, "\u00c3\u00a9": 3}},
        "added_tokens": [{"id": 4, "content": "<eos>"}],
    }

    def test_decode(self):
        dec = kl3m.Decoder(self.TOKENIZER)
        self.assertEqual(dec.decode([0, 1, 2]), "Hello world\n")

    def test_multibyte_characters_come_from_byte_pairs(self):
        # the two byte symbols U+00C3 U+00A9 stand for the UTF-8 bytes 0xC3 0xA9, the character e-acute
        self.assertEqual(kl3m.Decoder(self.TOKENIZER).decode([3]), "\u00e9")

    def test_added_tokens_and_unknown_ids(self):
        dec = kl3m.Decoder(self.TOKENIZER)
        self.assertEqual(dec.decode([0, 4, 999]), "Hello<eos>")

    def test_loads_from_a_file(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tokenizer.json"
            p.write_text(json.dumps(self.TOKENIZER), encoding="utf-8")
            self.assertEqual(kl3m.Decoder(str(p)).decode([0]), "Hello")


class SampleRecord(unittest.TestCase):
    def test_record_decodes_only_the_first_tokens(self):
        dec = mock.Mock()
        dec.decode.return_value = "text"
        ids = list(range(kl3m.MAX_SAMPLE_TOKENS + 10))
        rec = kl3m.sample_record("s3://x/y", "text/plain", ids, dec)
        self.assertEqual(rec, {"identifier": "s3://x/y", "mime_type": "text/plain", "n_tokens": len(ids), "text": "text"})
        self.assertEqual(len(dec.decode.call_args[0][0]), kl3m.MAX_SAMPLE_TOKENS)

    def test_rows_api_sampling_writes_json_lines(self):
        dec = kl3m.Decoder(DecoderTests.TOKENIZER)
        rows = {"rows": [{"row": {"identifier": "id-%d" % i, "mime_type": "text/plain", "tokens": [0, 1]}} for i in range(5)]}
        out = io.StringIO()
        with (
            mock.patch.object(kl3m.huggingface, "total_rows", return_value=1000),
            mock.patch.object(kl3m.http, "get_json", return_value=rows) as gj,
        ):
            n = kl3m.sample_via_rows_api("alea-institute/x", dec, 5, out)
        self.assertEqual(n, 5)
        first = json.loads(out.getvalue().splitlines()[0])
        self.assertEqual(first, {"identifier": "id-0", "mime_type": "text/plain", "n_tokens": 2, "text": "Hello world"})
        self.assertEqual(gj.call_args[1]["params"]["length"], 5)


if __name__ == "__main__":
    unittest.main()
