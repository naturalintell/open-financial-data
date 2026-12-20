import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tests  # noqa: F401
from ofd import catalog, config, harness
from tests.support import add_source, record, repo

NEEDS_KEY = '''"""Fetch needs-key: asks for a key before anything else."""
from ofd import config


def fetch(out_dir, limit=None):
    config.require("OFD_TEST_NO_SUCH_KEY", "Free key: https://example.org/keys")
'''

LEAKS = '''"""Fetch leaky: writes nothing useful and fails with the key in the message."""
import os


def fetch(out_dir, limit=None):
    raise RuntimeError("HTTP 403 for https://example.org/api?key=" + os.environ["OFD_TEST_SECRET_KEY"])
'''


class Redact(unittest.TestCase):
    def test_redact_reaches_nested_values(self):
        got = harness.redact(
            {"error": "GET /x?key=s3cr3t-value", "files": [{"name": "s3cr3t-value.txt", "bytes": 3}], "n": 1}, ["s3cr3t-value"]
        )
        self.assertEqual(got, {"error": "GET /x?key=<redacted>", "files": [{"name": "<redacted>.txt", "bytes": 3}], "n": 1})

    def test_redact_also_covers_url_encoded_forms(self):
        secret = "ab+cd/ef="
        text = "GET /x?key=%s then %s and %s" % (secret, "ab%2Bcd%2Fef%3D", "ab%2bcd")
        self.assertEqual(harness.redact(text, [secret]), "GET /x?key=<redacted> then <redacted> and ab%2bcd")
        self.assertEqual(harness.redact("q=a+b%26c", ["a b&c"]), "q=<redacted>")

    def test_env_file_with_bom_and_export_is_read_for_secrets(self):
        with repo() as root:
            (root / ".env").write_bytes(b"\xef\xbb\xbfexport OFD_KEY=long-secret-value # note\n")
            self.assertIn("long-secret-value", harness._secrets(catalog.load_source("example-bulk")))

    def test_secrets_come_from_env_file_and_the_sources_own_keys(self):
        with repo() as root:
            (root / ".env").write_text("OFD_CONTACT=someone@example.org\nSHORT=abc\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {"EXAMPLE_API_KEY": "key-from-the-shell"}):
                secrets = harness._secrets(catalog.load_source("example-text"))
        self.assertIn("someone@example.org", secrets)
        self.assertIn("key-from-the-shell", secrets)
        self.assertNotIn("abc", secrets)  # too short to redact safely


class Headline(unittest.TestCase):
    def test_picks_the_exception_line_over_a_trailing_html_body(self):
        error = "Traceback (most recent call last):\n  File x\nofd.http.FetchError: HTTP 403 for https://example.org/a: <html>\n<body>\nDenied\n</body>"
        self.assertEqual(harness.headline(error), "ofd.http.FetchError: HTTP 403 for https://example.org/a: <html>")

    def test_falls_back_to_the_last_line(self):
        self.assertEqual(harness.headline("timeout after 300s\n"), "timeout after 300s")
        self.assertEqual(harness.headline(""), "")


class Tidy(unittest.TestCase):
    def test_excerpt_is_cut_and_emails_masked(self):
        rec = harness.tidy({"status": "passed", "preview": "name,email\nJane Roe,jane.roe@mail.example.org\n" + "x" * 900}, {})
        self.assertEqual(len(rec["preview"]), harness.PREVIEW_CHARS)
        self.assertIn("Jane Roe,<email>", rec["preview"])
        self.assertNotIn("@", rec["preview"])

    def test_retidy_rewrites_old_records_and_is_idempotent(self):
        with repo() as root:
            path = root / "sources" / "banking" / "example-bulk" / "test.json"
            path.write_text(json.dumps({"status": "passed", "preview": "a@b.example " * 100, "total_bytes": 9}), encoding="utf-8")
            self.assertTrue(harness.retidy("example-bulk"))
            rec = json.loads(path.read_text())
            self.assertEqual((rec["status"], rec["total_bytes"]), ("passed", 9))
            self.assertLessEqual(len(rec["preview"]), harness.PREVIEW_CHARS)
            self.assertNotIn("@", rec["preview"])
            self.assertFalse(harness.retidy("example-bulk"))
            self.assertFalse(harness.retidy("example-blocked"))  # no test.json: nothing to do


class Measure(unittest.TestCase):
    def test_measure_previews_text_and_skips_binaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            text = Path(tmp) / "a.txt"
            text.write_text("Total assets rose in the quarter. " * 50, encoding="utf-8")
            page = Path(tmp) / "b.html"
            page.write_text("<html><script>x()</script><p>Deposits fell.</p></html>", encoding="utf-8")
            binary = Path(tmp) / "c.bin"
            binary.write_bytes(b"\x00\x01\x02" * 100)
            got = harness.measure([binary, text, page])
        self.assertTrue(got["preview"].startswith("Total assets rose"))
        self.assertGreater(got["sample_tokens"], 100)
        self.assertGreater(got["bytes_per_token"], 2)
        self.assertEqual(harness.measure([binary]), {"preview": ""})


class Run(unittest.TestCase):
    def test_run_calls_fetch_in_process(self):
        with repo() as root:
            result = harness.run("example-bulk", root / "data" / "example-bulk", limit=2)
            self.assertEqual(result["records"], 2)
            self.assertEqual(len(list((root / "data" / "example-bulk").iterdir())), 2)

    def test_test_writes_passed_evidence(self):
        with repo() as root:
            rec = harness.test("example-bulk")
            on_disk = json.loads((root / "sources" / "banking" / "example-bulk" / "test.json").read_text())
        self.assertEqual(rec, on_disk)
        self.assertEqual(rec["status"], "passed")
        self.assertEqual((rec["limit"], rec["n_files"], rec["records"]), (2, 2, 2))
        self.assertGreater(rec["total_bytes"], 1000)
        self.assertIn("Quarterly report", rec["preview"])
        self.assertTrue(rec["tested_at"].endswith("Z"))

    def test_blocked_source_is_recorded_as_blocked_without_running_anything(self):
        with repo():
            rec = harness.test("example-blocked")
        self.assertEqual(rec["status"], "blocked")
        self.assertIn("Terms forbid", rec["error"])

    def test_missing_key_is_needs_setup_not_failed(self):
        with repo() as root:
            folder = add_source(root, record("needs-key"))
            (folder / "fetch.py").write_text(NEEDS_KEY, encoding="utf-8")
            catalog.paths(refresh=True)
            with mock.patch.dict(os.environ, {"OFD_TEST_NO_SUCH_KEY": ""}):
                rec = harness.test("needs-key")
        self.assertEqual(rec["status"], "needs_setup")
        self.assertEqual(rec["needs_setup"]["var"], "OFD_TEST_NO_SUCH_KEY")

    def test_failure_is_recorded_with_the_key_scrubbed_and_paths_relative(self):
        with repo() as root:
            folder = add_source(
                root, record("leaky", manual_setup={"required": True, "steps": ["get a key"], "env": ["OFD_TEST_SECRET_KEY"]})
            )
            (folder / "fetch.py").write_text(LEAKS, encoding="utf-8")
            catalog.paths(refresh=True)
            with mock.patch.dict(os.environ, {"OFD_TEST_SECRET_KEY": "sk-live-0123456789"}):
                rec = harness.test("leaky")
            text = (folder / "test.json").read_text()
        self.assertEqual(rec["status"], "failed")
        self.assertIn("RuntimeError", rec["error"])
        self.assertNotIn("sk-live-0123456789", text)
        self.assertIn("<redacted>", text)
        self.assertNotIn(str(config.ROOT), text)
        self.assertNotIn(str(root), text)
        self.assertIn('\\"sources/banking/leaky/fetch.py\\"', text)


if __name__ == "__main__":
    unittest.main()
