import csv
import io
import json
import unittest

import tests  # noqa: F401
from ofd import catalog, render
from tests.support import repo

COLLECTIONS = {
    "collections": [
        {"slug": "prose", "title": "Prose", "for": "Text", "intro": ["Sources that are mostly text."], "filter": {"kinds": ["text"]}},
        {"slug": "banks", "title": "Banks", "for": "Banking", "intro": [], "filter": {"verticals": ["banking"], "include_blocked": True}},
    ]
}


class Text(unittest.TestCase):
    def test_md_escapes_what_would_break_a_table_or_become_markup(self):
        self.assertEqual(render.md("a|b"), "a\\|b")
        self.assertEqual(render.md("  two\n lines "), "two lines")
        self.assertEqual(render.md(None), "")
        self.assertNotIn("<b>", render.md("<b>bold</b>"))
        self.assertIn("\\*", render.md("5 * 3"))

    def test_code_survives_backticks_and_pipes(self):
        self.assertEqual(render.code("x"), "`x`")
        self.assertEqual(render.code("a`b"), "``a`b``")
        self.assertEqual(render.code("`x`"), "`` `x` ``")
        self.assertEqual(render.code("a|b"), "`a\\|b`")

    def test_shorten_cuts_on_a_word(self):
        self.assertEqual(render.shorten("short", 20), "short")
        self.assertEqual(render.shorten("one two three four", 12), "one two…")

    def test_link_only_links_http(self):
        self.assertEqual(render.link("site", "https://example.org/a b"), "[site](https://example.org/a%20b)")
        self.assertEqual(render.link("site", "javascript:alert(1)"), "site")
        self.assertEqual(render.link("site", None), "site")

    def test_fill_replaces_between_markers_and_leaves_unmarked_text_alone(self):
        text = "a\n<!-- stats:start -->\nold\n<!-- stats:end -->\nb\n"
        block = render.STATS_START + "\nnew\n" + render.STATS_END
        self.assertEqual(render.fill(text, render.STATS_START, render.STATS_END, block), "a\n" + block + "\nb\n")
        self.assertEqual(render.fill("no markers", render.STATS_START, render.STATS_END, block), "no markers")


class Select(unittest.TestCase):
    def nodes(self):
        with repo():
            return catalog.real_nodes(catalog.build_graph())

    def ids(self, spec):
        return [n["id"] for n in render.select(self.nodes(), spec)]

    def test_filters(self):
        self.assertEqual(self.ids({"kinds": ["text"]}), ["example-text"])
        self.assertEqual(self.ids({"verticals": ["banking"]}), ["example-bulk"])
        self.assertEqual(self.ids({"verticals": ["banking"], "include_blocked": True}), ["example-blocked", "example-bulk"])
        self.assertEqual(self.ids({"max_difficulty": 1}), ["example-bulk"])
        self.assertEqual(self.ids({"statuses": ["tested"]}), ["example-bulk"])
        self.assertEqual(self.ids({"min_tokens": 2000000}), ["example-text"])
        self.assertEqual(self.ids({"any_word": ["BULK"]}), ["example-bulk"])
        self.assertEqual(self.ids({"id_prefixes": ["example-t"], "any_word": ["bulk"]}), ["example-text", "example-bulk"])
        self.assertEqual(self.ids({"redistribution": ["yes"], "top": 1}), ["example-text"])

    def test_ids_are_always_included_and_an_empty_filter_selects_nothing_else(self):
        self.assertEqual(self.ids({"ids": ["example-blocked"]}), ["example-blocked"])
        self.assertEqual(self.ids({}), [])


class Outputs(unittest.TestCase):
    def build(self, root):
        (root / "collections.json").write_text(json.dumps(COLLECTIONS), encoding="utf-8")
        return catalog.build_graph()

    def test_every_expected_file_is_generated(self):
        with repo() as root:
            out = {p.relative_to(root).as_posix(): text for p, text in render.outputs(self.build(root)).items()}
        for path in (
            "README.md",
            ".env.example",
            "sources/README.md",
            "sources/banking/README.md",
            "sources/regulation/README.md",
            "sources/banking/example-bulk/README.md",
            "sources/banking/example-blocked/README.md",
            "collections/README.md",
            "collections/prose.md",
            "catalog/index.jsonl",
            "catalog/sources.csv",
            "catalog/setup.md",
            "catalog/credits.md",
            "schema/source.schema.json",
        ):
            self.assertIn(path, out)
        self.assertTrue(all(text.endswith("\n") for text in out.values()))

        page = out["sources/banking/example-bulk/README.md"]
        self.assertTrue(page.startswith("# Example bulk files\n"))
        self.assertIn("./ofd fetch example-bulk --limit 2", page)
        self.assertIn("Tested live", page)
        self.assertIn("(../../regulation/example-text/)", page)
        blocked = out["sources/banking/example-blocked/README.md"]
        self.assertIn("Terms forbid automated collection.", blocked)
        self.assertNotIn("./ofd fetch example-blocked", blocked)

        rows = [json.loads(line) for line in out["catalog/index.jsonl"].splitlines()]
        self.assertEqual(sorted(r["id"] for r in rows), ["example-blocked", "example-bulk", "example-text"])
        table = list(csv.DictReader(io.StringIO(out["catalog/sources.csv"])))
        self.assertEqual(len(table), 3)
        self.assertEqual({r["id"]: r["status"] for r in table}["example-bulk"], "tested")

        self.assertIn("EXAMPLE_API_KEY=", out[".env.example"])
        self.assertIn("OFD_CONTACT=", out[".env.example"])
        self.assertIn("EXAMPLE_API_KEY", out["catalog/setup.md"])
        self.assertIn("**3**", out["README.md"])
        self.assertIn("financial datasets.** 3 public data sources", out["README.md"])
        json.loads(out["schema/source.schema.json"])

    def test_build_is_deterministic_and_check_notices_edits(self):
        with repo() as root:
            g = self.build(root)
            self.assertTrue(render.stale(g))
            self.assertGreater(render.write(g, with_graph=False), 10)
            g = catalog.build_graph()
            self.assertEqual(render.stale(g), [])
            self.assertEqual(render.write(g, with_graph=False), 0)
            page = root / "sources" / "banking" / "example-bulk" / "README.md"
            page.write_text(page.read_text(encoding="utf-8") + "edited by hand\n", encoding="utf-8")
            self.assertEqual(render.stale(g), [page])

    def test_headline_leaves_blocked_sources_out(self):
        with repo():
            h = render.headline(catalog.build_graph()["stats"])
        self.assertEqual((h["sources"], h["fetchers"], h["tested"], h["blocked"], h["available_sources"]), (3, 2, 1, 1, 2))
        self.assertEqual(h["tokens"], 3500000)
        self.assertEqual(h["bytes"], 8000000)
        self.assertEqual(h["text_tokens"], 2500000)


if __name__ == "__main__":
    unittest.main()
