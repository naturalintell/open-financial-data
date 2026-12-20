import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tests  # noqa: F401
from ofd import config


class Config(unittest.TestCase):
    def test_parse_env(self):
        text = "# comment\n\nA=1\nB = two words \nC=\"quoted\"\nEMPTY=\nnot a pair\nD='x=y'\n"
        self.assertEqual(config.parse_env(text), {"A": "1", "B": "two words", "C": "quoted", "D": "x=y"})

    def test_parse_env_bom_export_and_comments(self):
        text = "\ufeffA=1\nexport B=two\nexport  C = 'x'\nD=value # trailing comment\nE=\"has # hash\" # and a comment\nF='a#b'\nG=a#b\nexportX=1\n"
        self.assertEqual(
            config.parse_env(text),
            {"A": "1", "B": "two", "C": "x", "D": "value", "E": "has # hash", "F": "a#b", "G": "a#b", "exportX": "1"},
        )

    def test_load_env_reads_a_bom_and_fills_empty_variables_but_not_set_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, ".env").write_bytes(b"\xef\xbb\xbfOFD_T_EMPTY=from-file\nOFD_T_SET=from-file\nOFD_T_NEW=new\n")
            env = {"OFD_T_EMPTY": "", "OFD_T_SET": "from-shell"}
            with (
                mock.patch.dict(os.environ, env),
                mock.patch.object(config, "ROOT", Path(tmp)),
                mock.patch.object(config, "_env_loaded", False),
            ):
                config.load_env()
                self.assertEqual(os.environ["OFD_T_EMPTY"], "from-file")
                self.assertEqual(os.environ["OFD_T_SET"], "from-shell")
                self.assertEqual(os.environ["OFD_T_NEW"], "new")

    def test_get_treats_empty_as_unset(self):
        with mock.patch.dict(os.environ, {"OFD_TEST_EMPTY": "  ", "OFD_TEST_SET": " v "}):
            self.assertIsNone(config.get("OFD_TEST_EMPTY"))
            self.assertEqual(config.get("OFD_TEST_EMPTY", "d"), "d")
            self.assertEqual(config.get("OFD_TEST_SET"), "v")

    def test_require_raises_needs_setup_with_instructions(self):
        with mock.patch.dict(os.environ, {"OFD_TEST_MISSING": ""}), self.assertRaises(config.NeedsSetup) as caught:
            config.require("OFD_TEST_MISSING", "Free key: https://example.org/keys")
        self.assertEqual(caught.exception.var, "OFD_TEST_MISSING")
        self.assertIn("https://example.org/keys", str(caught.exception))

    def test_layout(self):
        self.assertTrue((config.ROOT / "taxonomy.json").exists())
        self.assertEqual(config.PACKAGE_PARENT.name, "src")
        self.assertTrue(config.PROJECT_URL.startswith("https://github.com/"))


if __name__ == "__main__":
    unittest.main()
