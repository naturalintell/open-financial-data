"""Unit tests for ofd.kit.sitemap: sitemap parsing, URL selection and PDF link harvesting, no network."""

import gzip
import re
import unittest

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd.kit import sitemap

URLSET = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.org/pubs/a?x=1&amp;y=2</loc><lastmod>2020-01-02</lastmod></url>
  <url>
    <loc>
      https://example.org/pubs/b.pdf
    </loc>
  </url>
  <url><loc>https://example.org/other/c</loc><lastmod>2021-05-06</lastmod></url>
</urlset>"""

INDEX = """<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://example.org/sm1.xml</loc></sitemap>
  <sitemap><loc>https://example.org/sm2.xml?a=1&amp;b=2</loc></sitemap>
</sitemapindex>"""


class Parsing(unittest.TestCase):
    def test_urlset(self):
        subs, entries = sitemap.parse_sitemap(URLSET)
        self.assertEqual(subs, [])
        self.assertEqual(
            entries,
            [
                ("https://example.org/pubs/a?x=1&y=2", "2020-01-02"),
                ("https://example.org/pubs/b.pdf", ""),
                ("https://example.org/other/c", "2021-05-06"),
            ],
        )

    def test_index(self):
        subs, entries = sitemap.parse_sitemap(INDEX)
        self.assertEqual(subs, ["https://example.org/sm1.xml", "https://example.org/sm2.xml?a=1&b=2"])
        self.assertEqual(entries, [])

    def test_decode_gzip_and_plain(self):
        self.assertEqual(sitemap.decode_sitemap(gzip.compress(URLSET.encode())), URLSET)
        self.assertEqual(sitemap.decode_sitemap(URLSET.encode()), URLSET)

    def test_decode_replaces_bad_bytes(self):
        self.assertEqual(sitemap.decode_sitemap(b"ab\xffcd"), "ab\ufffdcd")


class Selecting(unittest.TestCase):
    ENTRIES = [("https://e.org/pubs/a", "1"), ("https://e.org/pubs/a", "2"), ("https://e.org/pubs/eli/b", ""), ("https://e.org/x", "")]

    def test_include_exclude_and_dedupe(self):
        got = sitemap.select_urls(self.ENTRIES, re.compile("/pubs/"), re.compile("/eli/"))
        self.assertEqual(got, [("https://e.org/pubs/a", "1")])

    def test_empty_exclude_pattern_excludes_nothing(self):
        got = sitemap.select_urls(self.ENTRIES, re.compile("/pubs/"), re.compile(""))
        self.assertEqual([u for u, _ in got], ["https://e.org/pubs/a", "https://e.org/pubs/eli/b"])
        self.assertEqual(len(sitemap.select_urls(self.ENTRIES, re.compile("/pubs/"))), 2)

    def test_spread(self):
        items = list(range(100))
        self.assertEqual(sitemap.spread(items, 4), [0, 25, 50, 75])
        self.assertEqual(sitemap.spread(items, None), items)
        self.assertEqual(sitemap.spread(items, 500), items)

    def test_slug(self):
        self.assertEqual(sitemap.slug("https://e.org/a/b c/d.pdf"), "a_b_c_d.pdf")
        self.assertEqual(sitemap.slug("https://e.org/a?id=7"), "a__id_7")
        self.assertEqual(sitemap.slug("https://e.org/"), "index")
        self.assertEqual(len(sitemap.slug("https://e.org/" + "x" * 400)), 150)


class PdfLinks(unittest.TestCase):
    HTML = """
    <a href="/files/one.pdf">one</a>
    <a href='https://www.example.org/files/two.PDF?download=1&amp;v=2'>two</a>
    <a href="/files/one.pdf#page=2">dup-ish</a>
    <a href="/files/one.pdf">dup</a>
    <a href="https://cdn.other.com/three.pdf">offsite</a>
    <a href="/page.html">page</a>
    """

    def test_same_host_only(self):
        got = sitemap.pdf_links(self.HTML, "https://example.org/pubs/x")
        self.assertEqual(
            got,
            [
                "https://example.org/files/one.pdf",
                "https://www.example.org/files/two.PDF?download=1&v=2",
                "https://example.org/files/one.pdf#page=2",
            ],
        )

    def test_any_host(self):
        got = sitemap.pdf_links(self.HTML, "https://example.org/pubs/x", same_host_only=False)
        self.assertIn("https://cdn.other.com/three.pdf", got)
        self.assertEqual(len(got), 4)

    def test_relative_to_base(self):
        got = sitemap.pdf_links('<a href="rel.pdf">r</a>', "https://example.org/pubs/x")
        self.assertEqual(got, ["https://example.org/pubs/rel.pdf"])


if __name__ == "__main__":
    unittest.main()
