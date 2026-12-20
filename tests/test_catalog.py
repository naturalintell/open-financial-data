import json
import unittest

import tests  # noqa: F401
from ofd import catalog
from tests.support import add_source, record, repo


class Derived(unittest.TestCase):
    def test_status_of(self):
        blocked = {"fetch": {"declared": "blocked"}}
        self.assertEqual(catalog.status_of({}, None), "untested")
        self.assertEqual(catalog.status_of({}, {"status": "passed"}), "tested")
        self.assertEqual(catalog.status_of({}, {"status": "needs_setup"}), "needs_setup")
        self.assertEqual(catalog.status_of({}, {"status": "failed"}), "failed")
        self.assertEqual(catalog.status_of(blocked, None), "blocked")
        self.assertEqual(catalog.status_of(blocked, {"status": "failed"}), "blocked")
        self.assertEqual(catalog.status_of({}, {"status": "something else"}), "untested")

    def test_counted_tokens(self):
        self.assertEqual(catalog.counted_tokens({"size": {"tokens_estimate": 100}}), 100)
        self.assertEqual(catalog.counted_tokens({"size": {"tokens_estimate": 100, "unique_fraction": 0.25}}), 25)
        self.assertEqual(catalog.counted_tokens({"size": {"tokens_estimate": 100, "corpus_value": "marginal"}}), 0)
        self.assertEqual(catalog.counted_tokens({}), 0)

    def test_country_of(self):
        self.assertEqual(catalog.country_of("US"), "US")
        self.assertEqual(catalog.country_of("US-NY"), "US")
        self.assertEqual(catalog.country_of("EU"), "EU")
        self.assertEqual(catalog.country_of("Global"), "Global")


class Validate(unittest.TestCase):
    def errors(self, root, source_id, fetcher=True, **changes):
        add_source(root, record(source_id, **changes), fetcher=fetcher)
        catalog.paths(refresh=True)
        return catalog.validate(source_id)[0]

    def test_the_fixture_is_valid(self):
        with repo():
            for source_id in catalog.source_ids():
                self.assertEqual(catalog.validate(source_id)[0], [], source_id)

    def test_rejections(self):
        cases = {
            "bad-vertical": ({"vertical": "nope"}, "vertical"),
            "bad-jurisdiction": ({"jurisdiction": "Global (OECD members)"}, "jurisdiction"),
            "bad-level": ({"difficulty": {"level": 9}}, "difficulty.level"),
            "bad-licence": ({"license": {"redistribution": "maybe"}}, "license.redistribution"),
            "bad-tokens": ({"size": {"tokens_estimate": 0}}, "tokens_estimate"),
            "bool-tokens": ({"size": {"tokens_estimate": True}}, "tokens_estimate"),
            "no-method": ({"size": {"method": ""}}, "size.method"),
            "overlap-unnamed": ({"size": {"unique_fraction": 0.5}}, "overlaps_with"),
            "setup-no-steps": ({"manual_setup": {"required": True}}, "manual_setup.steps"),
            "bad-edge": ({"edges": [{"to": "example-bulk", "type": "likes"}]}, "edges[0].type"),
            "self-edge": ({"edges": [{"to": "self-edge", "type": "complements"}]}, "itself"),
            "no-prior-art-search": ({"prior_art_searched": ""}, "prior_art"),
            "bad-prior-art": ({"prior_art": [{"name": "x", "url": "https://x", "used": "adapted"}]}, "prior_art[0].used"),
            "nan-tokens": ({"size": {"tokens_estimate": float("nan")}}, "tokens_estimate"),
            "inf-tokens": ({"size": {"tokens_estimate": float("inf")}}, "tokens_estimate"),
            "inf-bytes": ({"size": {"bytes_estimate": float("inf")}}, "size.bytes_estimate"),
            "nan-records": ({"size": {"records_estimate": float("nan")}}, "size.records_estimate"),
            "bool-level": ({"difficulty": {"level": True}}, "difficulty.level"),
            "float-level": ({"difficulty": {"level": 2.0}}, "difficulty.level"),
            "render-as-text": (
                {"construction": {"method": "render", "inputs": ["rows"], "steps": ["template"]}, "size": {"kind": "text"}},
                "render",
            ),
        }
        with repo() as root:
            for source_id, (changes, expected) in cases.items():
                errors = self.errors(root, source_id, **changes)
                self.assertTrue(any(expected in e for e in errors), "%s: %s" % (source_id, errors))

    def test_wrong_types_are_errors_not_exceptions(self):
        bad = {
            "size": "big",
            "license": ["MIT"],
            "access": 3,
            "difficulty": "hard",
            "fetch": [],
            "manual_setup": "none",
            "leads": 5,
            "edges": [{"to": "example-bulk", "type": ["complements"]}],
        }
        with repo() as root:
            for field, value in bad.items():
                errors = self.errors(root, "wrong-" + field.replace("_", "-"), **{field: value})
                self.assertTrue(errors, field)
            folder = add_source(root, record("wrong-vertical"))
            rec = json.loads((folder / "source.json").read_text())
            (folder / "source.json").write_text(json.dumps(dict(rec, vertical=["banking"])), encoding="utf-8")
            catalog.paths(refresh=True)
            self.assertTrue(catalog.validate("wrong-vertical")[0])
            errors = self.errors(root, "wrong-everything", **bad)
            for name in ("size", "license", "access", "difficulty", "manual_setup"):
                self.assertIn("%s must be an object" % name, errors)

    def test_source_json_that_is_not_an_object(self):
        with repo() as root:
            for text in ("[]", "42", '"x"', "null"):
                (root / "sources" / "banking" / "example-bulk" / "source.json").write_text(text, encoding="utf-8")
                errors, _ = catalog.validate("example-bulk")
                self.assertTrue(errors, text)

    def test_the_same_id_in_two_verticals_is_an_error_naming_both_folders(self):
        with repo() as root:
            add_source(root, record("example-bulk", vertical="crypto"))
            catalog.paths(refresh=True)
            self.assertEqual(list(catalog.duplicates()), ["example-bulk"])
            errors = catalog.validate("example-bulk")[0]
            joined = " ".join(errors)
            self.assertIn("sources/banking/example-bulk", joined)
            self.assertIn("sources/crypto/example-bulk", joined)

    def test_blocked_source_must_not_ship_a_fetcher(self):
        blocked = {"fetch": {"declared": "blocked", "blocked_reason": "terms"}}
        with repo() as root:
            self.assertTrue(any("must not ship" in e for e in self.errors(root, "blocked-with-code", **blocked)))
            self.assertEqual(self.errors(root, "blocked-without-code", fetcher=False, **blocked), [])
            self.assertTrue(any("fetch.py is missing" in e for e in self.errors(root, "open-without-code", fetcher=False)))

    def test_folder_must_match_vertical_and_id(self):
        with repo() as root:
            folder = add_source(root, record("moved"))
            (root / "sources" / "crypto").mkdir()
            folder.rename(root / "sources" / "crypto" / "moved")
            catalog.paths(refresh=True)
            self.assertTrue(any("move the folder" in e for e in catalog.validate("moved")[0]))
            add_source(root, dict(record("right-name"), id="wrong-name"))
            (root / "sources" / "banking" / "wrong-name").rename(root / "sources" / "banking" / "right-name")
            catalog.paths(refresh=True)
            self.assertTrue(any("does not match directory" in e for e in catalog.validate("right-name")[0]))

    def test_broken_json_is_reported_not_raised(self):
        with repo() as root:
            (root / "sources" / "banking" / "example-bulk" / "source.json").write_text("{not json", encoding="utf-8")
            errors, _ = catalog.validate("example-bulk")
            self.assertEqual(len(errors), 1)
            self.assertIn("not valid JSON", errors[0])


class Graph(unittest.TestCase):
    def test_stats(self):
        with repo():
            g = catalog.build_graph()
        st = g["stats"]
        self.assertEqual(st["sources"], 3)
        self.assertEqual(st["fetchers"], 2)
        self.assertEqual(st["by_status"], {"tested": 1, "untested": 1, "blocked": 1})
        self.assertEqual(st["countries"], 2)
        self.assertEqual(st["wanted"], 1)
        self.assertEqual(st["leads"], 3)
        # Blocked sources are left out of the totals; the overlapping half of example-text is not counted.
        self.assertEqual(st["available"]["sources"], 2)
        self.assertEqual(st["available"]["tokens"], 1000000 + 2500000)
        self.assertEqual(st["available"]["tokens_raw"], 6000000)
        self.assertEqual(st["available"]["bytes"], 8000000)
        self.assertEqual(st["available"]["tokens_by_kind"], {"tabular": 1000000, "text": 2500000})
        self.assertEqual(st["all"]["sources"], 3)

    def test_nodes_edges_and_wanted_ghosts(self):
        with repo():
            g = catalog.build_graph()
            real = catalog.real_nodes(g)
            detail = catalog.source_detail(g, "example-bulk")
            compact = catalog.compact_graph(g)
            self.assertIsNone(catalog.source_detail(g, "no-such-source"))
        self.assertEqual(sorted(n["id"] for n in real), ["example-blocked", "example-bulk", "example-text"])
        ghosts = [n for n in g["nodes"] if n.get("ghost")]
        self.assertEqual([n["id"] for n in ghosts], ["not-catalogued-yet"])
        by_id = {n["id"]: n for n in real}
        self.assertEqual(by_id["example-bulk"]["status"], "tested")
        self.assertEqual(by_id["example-bulk"]["path"], "sources/banking/example-bulk")
        self.assertEqual(by_id["example-text"]["counted_tokens"], 2500000)
        self.assertIn(by_id["example-bulk"]["quality"]["grade"], "ABCDE")
        self.assertEqual(len(g["edges"]), 4)
        self.assertTrue(detail["id"] == "example-bulk" and detail.get("test"))
        json.dumps(compact)  # must be serialisable
        self.assertLess(len(json.dumps(compact)), len(json.dumps(g)))

    def test_signature_changes_with_the_records(self):
        with repo() as root:
            before = catalog.signature()
            self.assertEqual(before, catalog.signature())
            path = root / "sources" / "banking" / "example-bulk" / "source.json"
            path.write_text(path.read_text(encoding="utf-8").replace("Example bulk files", "Renamed"), encoding="utf-8")
            self.assertNotEqual(before, catalog.signature())

    def test_json_schema_mirrors_the_taxonomy(self):
        schema = catalog.json_schema()
        self.assertEqual(schema["type"], "object")
        self.assertIn("vertical", schema["properties"])
        self.assertEqual(sorted(schema["properties"]["vertical"]["enum"]), sorted(v["id"] for v in catalog.taxonomy()["verticals"]))
        for key in catalog.REQUIRED:
            self.assertIn(key, schema["required"])


if __name__ == "__main__":
    unittest.main()
