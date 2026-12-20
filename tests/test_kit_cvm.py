"""Unit tests for ofd.kit.cvm: listing parsing, target planning and head cutting."""

import tempfile
import unittest
from pathlib import Path

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd.kit import cvm

HTML = """<a href="../">../</a>
<a href="inf_diario_fi_202401.zip">inf_diario_fi_202401.zip</a>
<a href="inf_diario_fi_202402.zip">x</a>
<a href="meta/">meta/</a><a href="?C=N;O=D">sort</a><a href="cad.csv">cad.csv</a><a href="readme.txt">r</a>"""

BASE = "https://dados.cvm.gov.br/dados/FI/"


class Listing(unittest.TestCase):
    def test_list_links_keeps_only_zip_and_csv_files(self):
        self.assertEqual(cvm.list_links(HTML), ["inf_diario_fi_202401.zip", "inf_diario_fi_202402.zip", "cad.csv"])

    def test_plan_full_and_sample(self):
        listings = [("A/", ["a1.zip", "a2.zip"]), ("B/", ["b1.csv"])]
        full = cvm.plan_targets(listings, BASE, ["C/c.csv"], None)
        self.assertEqual(full, [BASE + "A/a1.zip", BASE + "A/a2.zip", BASE + "B/b1.csv", BASE + "C/c.csv"])
        sample = cvm.plan_targets(listings, BASE, ["C/c.csv"], 5)
        self.assertEqual(sample, [BASE + "A/a2.zip", BASE + "B/b1.csv", BASE + "C/c.csv"])

    def test_plan_empty_directory(self):
        self.assertEqual(cvm.plan_targets([("A/", [])], BASE, [], 5), [])

    def test_local_name(self):
        self.assertEqual(cvm.local_name(BASE + "DOC/CDA/DADOS/cda_202401.zip", BASE), "DOC__CDA__DADOS__cda_202401.zip")


class HeadLines(unittest.TestCase):
    def test_head_lines_keeps_header_plus_limit(self):
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "o.csv"
            n = cvm.head_lines(iter(["h\n", "1\n", "2\n", "3\n"]), dest, 2)
            self.assertEqual(n, 3)
            self.assertEqual(dest.read_text(), "h\n1\n2\n")

    def test_head_lines_short_input(self):
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "o.csv"
            self.assertEqual(cvm.head_lines(iter(["h\n"]), dest, 10), 1)


if __name__ == "__main__":
    unittest.main()
