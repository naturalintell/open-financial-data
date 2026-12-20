"""Unit tests for ofd.kit.pxweb: query building, tree walking and size-splitting over canned responses."""

import re
import tempfile
import unittest
from pathlib import Path

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd import http
from ofd.kit import pxweb

META = {
    "title": "Population",
    "variables": [
        {"code": "Region", "values": ["01", "02", "03"]},
        {"code": "Tid", "time": True, "values": ["2020", "2021", "2022", "2023"]},
    ],
}


class Pure(unittest.TestCase):
    def test_quote_path(self):
        self.assertEqual(pxweb.quote_path("https://h/api", "/A B/ä"), "https://h/api/A%20B/%C3%A4")

    def test_time_variable_detection(self):
        self.assertTrue(pxweb.is_time_variable({"code": "Tid"}))
        self.assertTrue(pxweb.is_time_variable({"code": "X", "time": True}))
        self.assertFalse(pxweb.is_time_variable({"code": "Region"}))
        self.assertEqual(pxweb.time_variable(META)["code"], "Tid")
        self.assertIsNone(pxweb.time_variable({"variables": [{"code": "a", "values": []}]}))

    def test_cell_count(self):
        self.assertEqual(pxweb.cell_count(META), 12)
        self.assertEqual(pxweb.cell_count({"variables": [{"code": "a", "values": []}]}), 1)

    def test_build_query_all(self):
        q = pxweb.build_query(META)
        self.assertEqual(q["response"], {"format": "csv"})
        self.assertEqual(q["query"][1], {"code": "Tid", "selection": {"filter": "all", "values": ["*"]}})

    def test_build_query_top_and_items(self):
        top = pxweb.build_query(META, top=3)["query"]
        self.assertEqual(top[1]["selection"], {"filter": "top", "values": ["3"]})
        self.assertEqual(top[0]["selection"]["filter"], "all")
        items = pxweb.build_query(META, time_values=["2020", "2021"])["query"]
        self.assertEqual(items[1]["selection"], {"filter": "item", "values": ["2020", "2021"]})

    def test_split_and_prefer(self):
        nodes = [{"type": "l", "id": "a", "text": "Misc"}, {"type": "t", "id": "t1"}, {"type": "l", "id": "b", "text": "Price index"}]
        tables, folders = pxweb.split_nodes(nodes)
        self.assertEqual([n["id"] for n in tables], ["t1"])
        self.assertEqual([n["id"] for n in pxweb.preferred_first(folders, re.compile("price", re.I))], ["b", "a"])

    def test_merge_csv_chunks(self):
        self.assertEqual(pxweb.merge_csv_chunks([b"h\n1\n", b"h\n2\n", b"h"]), [b"h\n1\n", b"2\n", b""])

    def test_table_file(self):
        self.assertEqual(pxweb.table_file("/A/B/t1"), "A__B__t1.csv")


TREE = {
    "": [{"type": "l", "id": "Misc", "text": "Misc"}, {"type": "l", "id": "Econ", "text": "Economy"}, {"type": "t", "id": "root"}],
    "/Misc": [{"type": "t", "id": "m1", "text": "M1"}],
    "/Econ": [{"type": "t", "id": "e1", "text": "E1"}, {"type": "t", "id": "e2", "text": "E2"}],
    "/Broken": http.FetchError("gone", 404),
}


def make_db(tree=TREE, poster=None, prefer=re.compile("econ", re.I)):
    def getter(url):
        path = url[len("https://px/api") :]
        node = tree[path]
        if isinstance(node, Exception):
            raise node
        return node

    return pxweb.PxWeb("https://px/api", 0, prefer, getter=getter, poster=poster, pause=lambda: None)


class Walk(unittest.TestCase):
    def test_full_walk_is_depth_first_tables_before_folders(self):
        found = make_db().walk()
        self.assertEqual([p for p, _ in found], ["/root", "/Misc/m1", "/Econ/e1", "/Econ/e2"])
        self.assertEqual(found[1][1], "M1")

    def test_sample_walk_prefers_matching_folders_and_stops(self):
        found = make_db().walk(limit=2)
        self.assertEqual([p for p, _ in found], ["/root", "/Econ/e1"])

    def test_unservable_node_reads_as_empty(self):
        tree = dict(TREE)
        tree[""] = [{"type": "l", "id": "Broken"}]
        self.assertEqual(make_db(tree).walk(), [])

    def test_other_errors_propagate(self):
        tree = {"": http.FetchError("boom", 500)}
        with self.assertRaises(http.FetchError):
            make_db(tree).walk()


class GetTable(unittest.TestCase):
    def test_single_request(self):
        sent = []

        def poster(url, body):
            sent.append((url, body))
            return b"h\n1\n"

        self.assertEqual(make_db(poster=poster).get_table("/Econ/e1", META, top=2), [b"h\n1\n"])
        self.assertEqual(sent[0][0], "https://px/api/Econ/e1")
        self.assertEqual(sent[0][1]["query"][1]["selection"]["filter"], "top")

    def test_splits_by_time_when_refused_and_halves_chunks(self):
        sizes = []

        def poster(url, body):
            sel = body["query"][1]["selection"]
            if sel["filter"] == "all" or (sel["filter"] == "item" and len(sel["values"]) > 1):
                raise http.FetchError("too big", 403)
            sizes.append(len(sel["values"]))
            return b"h\nrow-" + sel["values"][0].encode() + b"\n"

        chunks = make_db(poster=poster).get_table("/Econ/e1", META)
        self.assertEqual(sizes, [1, 1, 1, 1])
        self.assertEqual(chunks[0], b"h\nrow-2020\n")
        self.assertEqual(chunks[1:], [b"row-2021\n", b"row-2022\n", b"row-2023\n"])

    def test_unrelated_error_is_raised(self):
        def poster(url, body):
            raise http.FetchError("server", 500)

        with self.assertRaises(http.FetchError):
            make_db(poster=poster).get_table("/Econ/e1", META)

    def test_no_time_variable_cannot_split(self):
        def poster(url, body):
            raise http.FetchError("too big", 403)

        meta = {"variables": [{"code": "Region", "values": ["a", "b"]}]}
        with self.assertRaises(http.FetchError):
            make_db(poster=poster).get_table("/x", meta)


class Fetch(unittest.TestCase):
    def test_sample_fetch_writes_tables_and_catalogue(self):
        tree = {"": [{"type": "t", "id": "t1", "text": "T1"}], "/t1": META}

        def poster(url, body):
            return b"a,b\n1,2\n3,4\n"

        with tempfile.TemporaryDirectory() as d:
            res = make_db(tree, poster).fetch(d, limit=1)
            self.assertEqual(res["records"], 2)
            self.assertTrue((Path(d) / "data" / "t1.csv").exists())
            cat = (Path(d) / "structure" / "tables.jsonl").read_text()
            self.assertIn('"cells": 12', cat)
            self.assertIn("1 of 1 tables ok (0 failed), 2 rows", res["notes"])

    def test_failed_table_is_recorded(self):
        tree = {"": [{"type": "t", "id": "t1"}], "/t1": META}

        def poster(url, body):
            raise http.FetchError("nope", 500)

        with tempfile.TemporaryDirectory() as d:
            res = make_db(tree, poster).fetch(d, limit=1)
            self.assertIn("/t1\t", (Path(d) / "data" / "_failed.txt").read_text())
            self.assertEqual(res["records"], 0)

    def test_empty_tree_raises(self):
        with tempfile.TemporaryDirectory() as d, self.assertRaises(RuntimeError):
            make_db({"": []}).fetch(d)


if __name__ == "__main__":
    unittest.main()
