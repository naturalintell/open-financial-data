import unittest

import tests  # noqa: F401
from ofd import tokens


class Tokens(unittest.TestCase):
    def test_estimate_text_counts_words_digits_and_symbols(self):
        self.assertEqual(tokens.estimate_text(""), 0)
        self.assertEqual(tokens.estimate_text("ten words " * 5), int(10 * 1.3))
        self.assertEqual(tokens.estimate_text("12345"), 2)
        self.assertGreater(tokens.estimate_text("a,b;c"), tokens.estimate_text("a b c"))

    def test_strip_html_drops_tags_scripts_and_styles(self):
        page = "<html><style>p{color:red}</style><p>Net   income</p><script>var x = 1;</script><b>rose</b></html>"
        self.assertEqual(tokens.strip_html(page).split(), ["Net", "income", "rose"])

    def test_estimate_bytes_by_kind(self):
        self.assertEqual(tokens.estimate_bytes(4200, "prose"), 1000)
        self.assertEqual(tokens.estimate_bytes(14000, "pdf"), 1000)
        self.assertEqual(tokens.estimate_bytes(4000, "no-such-kind"), 1000)

    def test_human(self):
        self.assertEqual(tokens.human(0), "0")
        self.assertEqual(tokens.human(999), "999")
        self.assertEqual(tokens.human(1234567), "1.2M")
        self.assertEqual(tokens.human(46.5e12), "46.5T")
        self.assertEqual(tokens.human(None), "0")

    def test_human_bytes_is_decimal(self):
        self.assertEqual(tokens.human_bytes(512), "512 B")
        self.assertEqual(tokens.human_bytes(1_000_000), "1.0 MB")
        self.assertEqual(tokens.human_bytes(585.1e12), "585.1 TB")


if __name__ == "__main__":
    unittest.main()
