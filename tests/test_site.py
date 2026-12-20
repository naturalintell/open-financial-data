import json
import re
import unittest
from pathlib import Path
from unittest import mock

import tests  # noqa: F401
from ofd import config, site
from tests.support import repo


class Markdown(unittest.TestCase):
    def test_blocks(self):
        html = site.to_html("# Title\n\n<!-- note -->\n\nOne line\nsame paragraph.\n\n## Next\n\n- a\n- b\n\n1. one\n2. two\n")
        self.assertEqual(
            html.splitlines(),
            [
                "<h1>Title</h1>",
                "<p>One line same paragraph.</p>",
                "<h2>Next</h2>",
                "<ul><li>a</li><li>b</li></ul>",
                "<ol><li>one</li><li>two</li></ol>",
            ],
        )

    def test_fenced_code_is_escaped_and_left_alone(self):
        html = site.to_html("```bash\n./ofd fetch <id> --limit 5   # **not bold**\n```\n")
        self.assertEqual(html, "<pre><code>./ofd fetch &lt;id&gt; --limit 5   # **not bold**</code></pre>")

    def test_tables_with_escaped_pipes_and_empty_header(self):
        html = site.to_html("| | |\n|---|---|\n| Access | `a\\|b` |\n| Name | x \\| y |\n")
        self.assertNotIn("<thead>", html)
        self.assertIn("<tr><td>Access</td><td><code>a|b</code></td></tr>", html)
        self.assertIn("<td>x | y</td>", html)
        self.assertIn("<thead><tr><th>A</th><th>B</th></tr></thead>", site.to_html("| A | B |\n|---|---|\n| 1 | 2 |\n"))

    def test_inline(self):
        same = lambda target: target
        self.assertEqual(site.inline("**bold** and `code <x>`", same), "<strong>bold</strong> and <code>code &lt;x&gt;</code>")
        self.assertEqual(
            site.inline("[a \\| b](https://example.org/?q=1&r=2)", same), '<a href="https://example.org/?q=1&amp;r=2">a | b</a>'
        )
        self.assertEqual(site.inline("5 \\* 3 < 20 & \\<tag\\>", same), "5 * 3 &lt; 20 &amp; &lt;tag&gt;")
        self.assertEqual(site.inline("``a`b``", same), "<code>a`b</code>")
        linked_image = site.inline("[![alt text](img.png)](page.md)", same)
        self.assertEqual(linked_image, '<a href="page.md"><img src="img.png" alt="alt text" loading="lazy"></a>')

    def test_stray_hash_and_pipe_lines_become_paragraphs_instead_of_looping(self):
        # Each of these once made to_html loop forever: not a heading, not a table, so nothing consumed the line.
        for text in ("#hashtag", "##### five", "| stray pipe"):
            self.assertEqual(site.to_html(text), "<p>%s</p>" % text)
        self.assertEqual(site.to_html("#tag\nmore text\n\n## Real"), "<p>#tag more text</p>\n<h2>Real</h2>")

    def test_escaped_dollar(self):
        self.assertEqual(site.inline("costs \\$5", lambda t: t), "costs $5")

    def test_html_in_text_is_never_passed_through(self):
        html = site.to_html("<script>alert(1)</script> and [x](javascript:alert(1))\n")
        self.assertNotIn("<script>", html)
        self.assertNotIn("javascript:", html.split("and")[1])
        self.assertIn("x", html.split("and")[1])


class Layout(unittest.TestCase):
    def test_site_path(self):
        self.assertEqual(site.site_path("README.md"), "about/index.html")
        self.assertEqual(site.site_path("sources/README.md"), "sources/index.html")
        self.assertEqual(site.site_path("sources/banking/x/README.md"), "sources/banking/x/index.html")
        self.assertEqual(site.site_path("docs/methodology.md"), "docs/methodology/index.html")

    def test_resolver(self):
        pages = {p: site.site_path(p) for p in ("README.md", "sources/README.md", "sources/banking/x/README.md", "docs/methodology.md")}
        from_source = site.resolver("sources/banking/x/README.md", pages)
        self.assertEqual(from_source("https://example.org/"), "https://example.org/")
        self.assertEqual(from_source("#size"), "#size")
        self.assertEqual(from_source("../../README.md"), "../../")
        self.assertEqual(from_source("../../../docs/methodology.md#licences"), "../../../docs/methodology/#licences")
        self.assertEqual(from_source("fetch.py"), config.PROJECT_URL + "/blob/main/sources/banking/x/fetch.py")
        from_readme = site.resolver("README.md", pages)
        self.assertEqual(from_readme("sources/banking/x/"), "../sources/banking/x/")
        self.assertEqual(from_readme("docs/assets/viewer-graph.png"), "../docs/assets/viewer-graph.png")
        self.assertEqual(from_readme("LICENSE"), config.PROJECT_URL + "/blob/main/LICENSE")


class BaseUrl(unittest.TestCase):
    def test_base_url_is_escaped_in_canonical_link_and_sitemap(self):
        pages = {"README.md": "about/index.html"}
        page = site.page_html("README.md", "# T\n", pages, 'https://e.org/a&b"c')
        self.assertIn('href="https://e.org/a&amp;b&quot;c/about/"', page)
        with repo() as root:
            viewer = root / "viewer"
            viewer.mkdir()
            (viewer / "index.html").write_text("<html></html>", encoding="utf-8")
            with mock.patch.object(config, "VIEWER", viewer):
                site.export(root / "site", base_url="https://e.org/a&b")
            sitemap = (root / "site" / "sitemap.xml").read_text()
            self.assertIn("<loc>https://e.org/a&amp;b/</loc>", sitemap)
            self.assertNotIn("a&b", sitemap)


class Export(unittest.TestCase):
    def test_export_writes_viewer_data_pages_and_sitemap(self):
        viewer = config.VIEWER
        with repo() as root:
            (root / "viewer").mkdir()
            (root / "viewer" / "index.html").write_text(viewer.joinpath("index.html").read_text(encoding="utf-8"), encoding="utf-8")
            with mock.patch.object(config, "VIEWER", root / "viewer"):
                out = root / "site"
                n = site.export(out, base_url="https://example.org/ofd/")
                files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
                self.assertEqual(n, len(files))
                for path in (
                    "index.html",
                    "site.css",
                    "sitemap.xml",
                    "data/version.json",
                    "data/graph.json",
                    "data/source/example-bulk.json",
                    "data/code/example-bulk.txt",
                    "about/index.html",
                    "sources/index.html",
                    "sources/banking/example-bulk/index.html",
                ):
                    self.assertIn(path, files)
                self.assertNotIn("data/code/example-blocked.txt", files)
                self.assertNotIn("robots.txt", files)  # crawlers read it only at a host's root
                self.assertEqual(json.loads((out / "data" / "version.json").read_text())["live"], False)
                page = (out / "sources" / "banking" / "example-bulk" / "index.html").read_text(encoding="utf-8")
                self.assertIn("<title>Example bulk files: dataset, licence and Python fetcher · Open Financial Data</title>", page)
                self.assertIn('<link rel="canonical" href="https://example.org/ofd/sources/banking/example-bulk/">', page)
                self.assertIn(">Star on GitHub<", page)
                found = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
                data = json.loads(found.group(1))
                self.assertEqual(data["@type"], "Dataset")
                self.assertEqual(data["name"], "Example bulk files")
                self.assertEqual(data["sameAs"], "https://example.org/data")
                self.assertEqual(data["creator"]["name"], "Example Authority")
                self.assertEqual(data["temporalCoverage"], "2001/..")
                self.assertEqual(data["includedInDataCatalog"]["url"], "https://example.org/ofd/")
                blocked = (out / "sources" / "banking" / "example-blocked" / "index.html").read_text(encoding="utf-8")
                self.assertIn("dataset, licence and access notes · Open Financial Data</title>", blocked)
                self.assertIn('href="../../../site.css"', page)
                self.assertIn("<loc>https://example.org/ofd/sources/banking/example-bulk/</loc>", (out / "sitemap.xml").read_text())
                # Exporting again replaces the folder; a folder it did not write is left alone.
                site.export(out)
                self.assertFalse((out / "sitemap.xml").exists())
                other = Path(root / "precious")
                other.mkdir()
                (other / "keep.txt").write_text("mine")
                with self.assertRaises(SystemExit):
                    site.export(other)
                self.assertTrue((other / "keep.txt").exists())

    def test_the_front_page_carries_numbers_structured_data_and_links_a_crawler_can_follow(self):
        with repo() as root:
            (root / "viewer").mkdir()
            (root / "viewer" / "index.html").write_text(
                '<html><head><title>t</title>\n<meta name="description" content="d">\n<!-- site:head -->\n</head>'
                "<body><!-- site:pages --></body></html>",
                encoding="utf-8",
            )
            with mock.patch.object(config, "VIEWER", root / "viewer"):
                site.export(root / "site", base_url="https://example.org/ofd")
                front = (root / "site" / "index.html").read_text(encoding="utf-8")
                self.assertNotIn("site:head", front)
                self.assertNotIn("site:pages", front)
                self.assertRegex(front, r"<title>Open Financial Data: \d+ financial datasets with fetch code</title>")
                self.assertIn('<link rel="canonical" href="https://example.org/ofd/">', front)
                data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', front, re.S).group(1))
                self.assertEqual(data["@type"], "DataCatalog")
                self.assertIn('<a href="sources/banking/">Banking</a>', front)

    def test_structured_data_cannot_close_its_script_element(self):
        self.assertNotIn("</script>x", site.json_ld({"name": "</script>x"}))

    def test_robots_txt_is_written_only_for_a_site_at_the_root_of_its_host(self):
        with repo() as root:
            (root / "viewer").mkdir()
            (root / "viewer" / "index.html").write_text("<html></html>", encoding="utf-8")
            with mock.patch.object(config, "VIEWER", root / "viewer"):
                site.export(root / "site", base_url="https://example.org/")
                self.assertIn("Sitemap: https://example.org/sitemap.xml", (root / "site" / "robots.txt").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
