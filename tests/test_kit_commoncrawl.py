"""Unit tests for ofd.kit.commoncrawl: host and URL normalisation, index and WARC parsing, HTML to text (no network)."""

import gzip
import json
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

from ofd.kit import commoncrawl as cc


class Hosts(unittest.TestCase):
    def test_host_of(self):
        self.assertEqual(cc.host_of("http://WWW.Example.COM/path?q=1"), "www.example.com")
        self.assertEqual(cc.host_of("example.org"), "example.org")
        self.assertEqual(cc.host_of('"https://bank.example.net:8443/"'), "bank.example.net")

    def test_host_of_rejects(self):
        for bad in (
            None,
            "",
            "  ",
            "no dots",
            "someone@example.com",
            "localhost",
            "http://exa mple.com",
            "http://ünï.com",
            "http://a_b.com",
        ):
            self.assertIsNone(cc.host_of(bad), bad)

    def test_reg_domain(self):
        self.assertEqual(cc.reg_domain("www.example.com"), "example.com")
        self.assertEqual(cc.reg_domain("example.com"), "example.com")
        self.assertEqual(cc.reg_domain("www.bank.co.uk"), "bank.co.uk")
        self.assertEqual(cc.reg_domain("a.b.gov.au"), "b.gov.au")
        self.assertEqual(cc.reg_domain("www.example.de"), "example.de")

    def test_surt(self):
        self.assertEqual(cc.surt("example.com"), "com,example")
        self.assertEqual(cc.surt("www.example.co.uk"), "uk,co,example,www")

    def test_surt_bounds_cover_the_domain_and_subdomains_only(self):
        lo, hi = cc.surt_bounds("example.com")
        self.assertEqual((lo, hi), ("com,example)", "com,example-"))
        for key in ("com,example)/", "com,example,www)/a", "com,example,a,b)/x"):
            self.assertTrue(lo <= key < hi, key)
        for key in ("com,example2)/", "com,exampl)/", "com,examplf)/"):
            self.assertFalse(lo <= key < hi, key)

    def test_norm_url(self):
        self.assertEqual(cc.norm_url("https://www.example.com/a/b/#frag"), "example.com/a/b")
        self.assertEqual(cc.norm_url("http://example.com/a/b"), "example.com/a/b")
        self.assertEqual(cc.norm_url("http://example.com/"), "example.com")


class Spreading(unittest.TestCase):
    def test_spread(self):
        self.assertEqual(cc.spread(list(range(10)), 3), [0, 3, 6])
        items = [1, 2]
        self.assertIs(cc.spread(items, 2), items)
        self.assertEqual(cc.spread([], 3), [])

    def test_sample_hosts_is_sorted_and_deterministic(self):
        hosts = {"d.com", "a.com", "c.com", "b.com", "e.com", "f.com"}
        self.assertEqual(cc.sample_hosts(hosts, 3), ["a.com", "c.com", "e.com"])
        self.assertEqual(cc.sample_hosts(hosts, 10), sorted(hosts))


class Index(unittest.TestCase):
    def test_blocks_for_window(self):
        entries = [
            ("com,a)/", ("cdx-00000.gz", 0, 10)),
            ("com,example)/", ("cdx-00001.gz", 10, 10)),
            ("com,example,www)/p", ("cdx-00002.gz", 20, 10)),
            ("com,exampleb)/", ("cdx-00003.gz", 30, 10)),
            ("com,z)/", ("cdx-00004.gz", 40, 10)),
        ]
        lo, hi = cc.surt_bounds("example.com")
        # the block before the first key at or after lo can still hold rows of the domain
        self.assertEqual(
            cc.blocks_for_window(entries, lo, hi),
            [("cdx-00000.gz", 0, 10), ("cdx-00001.gz", 10, 10), ("cdx-00002.gz", 20, 10)],
        )
        self.assertEqual(cc.blocks_for_window(entries, lo, hi, max_blocks=2), [("cdx-00000.gz", 0, 10), ("cdx-00001.gz", 10, 10)])

    def test_blocks_for_window_edges(self):
        self.assertEqual(cc.blocks_for_window([], "a", "b"), [])
        entries = [("com,zzz)/", ("f", 0, 1))]
        self.assertEqual(cc.blocks_for_window(entries, "com,a)", "com,a-"), [])
        entries = [("com,a)/", ("f", 0, 1)), ("com,b)/", ("g", 1, 1))]
        # every key is before lo: the last block may still run into the range
        self.assertEqual(cc.blocks_for_window(entries, "com,c)", "com,c-"), [("g", 1, 1)])

    def test_parse_index_block(self):
        def line(key, ts, **fields):
            return "%s %s %s" % (key, ts, json.dumps(fields))

        ok = {
            "url": "https://example.com/a",
            "mime": "text/html",
            "status": "200",
            "digest": "D",
            "length": "100",
            "offset": "5",
            "filename": "crawl-data/x/warc/a.warc.gz",
            "languages": "eng",
        }
        text = "\n".join(
            [
                line("com,example)/a", "20260101", **ok),
                line("com,example)/b", "20260101", **{**ok, "status": "404"}),
                line("com,example)/c", "20260101", **{**ok, "filename": "crawl-data/x/robotstxt/r.warc.gz"}),
                line("com,other)/a", "20260101", **ok),
                "com,example)/d 20260101 {not json",
                "com,example)/e",
            ]
        )
        lo, hi = cc.surt_bounds("example.com")
        rows = cc.parse_index_block(text, lo, hi)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["url"], "https://example.com/a")
        self.assertEqual(set(rows[0]), set(cc.INDEX_FIELDS))


def warc_bytes(http_headers, body, warc_headers="WARC/1.0\r\nWARC-Type: response\r\nWARC-Truncated: length"):
    return warc_headers.encode() + b"\r\n\r\n" + http_headers.encode() + b"\r\n\r\n" + body


class Warc(unittest.TestCase):
    def test_plain_body(self):
        raw = warc_bytes("HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=UTF-8\r\nX-Other:  v ", b"<p>hi</p>")
        wh, hd, body = cc.parse_warc(raw)
        self.assertIn("WARC-Truncated", wh)
        self.assertEqual(hd, {"content-type": "text/html; charset=UTF-8", "x-other": "v"})
        self.assertEqual(body, b"<p>hi</p>")

    def test_gzip_and_deflate_bodies_are_undone(self):
        for enc, packed in (("gzip", gzip.compress(b"hello")), ("deflate", zlib.compress(b"hello"))):
            raw = warc_bytes("HTTP/1.1 200 OK\r\nContent-Encoding: %s" % enc, packed)
            self.assertEqual(cc.parse_warc(raw)[2], b"hello")

    def test_bad_encoding_keeps_the_raw_body(self):
        raw = warc_bytes("HTTP/1.1 200 OK\r\nContent-Encoding: gzip", b"not gzip")
        self.assertEqual(cc.parse_warc(raw)[2], b"not gzip")


class HtmlText(unittest.TestCase):
    PAGE = (
        b"<html><head><title>T</title><style>p{}</style></head><body><nav>Home About Contact Us Now</nav>"
        b"<h1>Fee schedule for all deposit accounts</h1><p>Monthly maintenance fee is waived with a minimum daily balance.</p>"
        b"<p>Short line</p><script>var x = 'ignored words in a script block';</script>"
        b"<footer>Member FDIC equal housing lender legal notice</footer><ul><li>one two three four five</li></ul></body></html>"
    )

    def test_drops_chrome_and_short_lines(self):
        text = cc.html_text(self.PAGE)
        self.assertEqual(
            text.splitlines(),
            [
                "Fee schedule for all deposit accounts",
                "Monthly maintenance fee is waived with a minimum daily balance.",
                "one two three four five",
            ],
        )

    def test_charset_from_header_and_from_meta(self):
        body = "<p>Cafe cr\u00e8me est servie ici chaque matin</p>".encode("latin-1")
        self.assertIn("cr\u00e8me", cc.html_text(body, "text/html; charset=ISO-8859-1"))
        meta = b'<meta charset="iso-8859-1">' + body
        self.assertIn("cr\u00e8me", cc.html_text(meta))

    def test_unknown_charset_falls_back_to_utf8(self):
        self.assertIn("one two three four", cc.html_text(b"<p>one two three four</p>", "text/html; charset=nonsense-9"))


class Orchestration(unittest.TestCase):
    def test_pull_pages_picks_html_and_pdf_and_dedupes(self):
        rows = [{"url": "https://e.com/%d" % i, "mime": "text/html"} for i in range(6)]
        rows += [{"url": "https://e.com/a.pdf", "mime": "application/pdf"}, {"url": "https://e.com/0", "mime": "text/html"}]
        pages = {}

        def fake_record(row):
            pages[row["url"]] = pages.get(row["url"], 0) + 1
            if row["url"].endswith(".pdf"):
                return "WARC-Truncated: length", {}, b"%PDF"
            return "", {"content-type": "text/html"}, b"<p>one two three four five</p>"

        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(cc, "warc_record", fake_record),
            mock.patch.object(cc, "pdf_text", return_value="pdf words"),
        ):
            stats = cc.pull_pages(d, "CC_host", rows, max_html=3, max_pdf=1)
            self.assertEqual([s["kind"] for s in stats], ["html", "html", "html", "pdf"])
            self.assertEqual(stats[0]["text"], "one two three four five")
            self.assertTrue(stats[3]["truncated"])
            self.assertEqual((Path(d) / "CC_host_3.pdf").read_bytes(), b"%PDF")
        self.assertEqual(sum(pages.values()), 4)

    def test_pull_pages_records_errors(self):
        rows = [{"url": "https://e.com/a", "mime": "text/html"}]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(cc, "warc_record", side_effect=RuntimeError("bad record")):
            self.assertEqual(cc.pull_pages(d, "t", rows), [{"url": "https://e.com/a", "error": "bad record"}])

    def test_fetch_hosts_sample_mode(self):
        def build(out_dir):
            Path(out_dir, "hosts.csv").write_text("domain\n")
            return {"h%02d.com" % i: {} for i in range(30)}

        captured = {}

        def fake_crawl_hosts(out_dir, hosts, crawls, max_html, max_pdf):
            captured.update(hosts=hosts, crawls=crawls, max_html=max_html, max_pdf=max_pdf)
            return ["idx.jsonl"], 7, 3, 1000

        with tempfile.TemporaryDirectory() as d, mock.patch.object(cc, "crawl_hosts", fake_crawl_hosts):
            res = cc.fetch_hosts(d, 50, build)
            self.assertEqual(len(captured["hosts"]), 12)  # sample mode never looks up more than 12 hosts
            self.assertEqual(captured["crawls"], [cc.SAMPLE_CRAWL])
            self.assertEqual((captured["max_html"], captured["max_pdf"]), (3, 1))
            self.assertEqual(res["records"], 7)
            self.assertEqual(res["files"], ["idx.jsonl", str(Path(d) / "hosts.csv"), str(Path(d) / "pages.jsonl")])
            self.assertIn("30 registrable domains", res["notes"])
            with (
                mock.patch.object(cc, "crawl_ids", return_value=["C5", "C4", "C3", "C2", "C1"]),
                mock.patch.dict("os.environ", {"OFD_CRAWLS": "2"}),
            ):
                cc.fetch_hosts(d, None, build)
            self.assertEqual(captured["crawls"], ["C5", "C4"])
            self.assertEqual(len(captured["hosts"]), 30)
            self.assertEqual((captured["max_html"], captured["max_pdf"]), (200, 50))


if __name__ == "__main__":
    unittest.main()
