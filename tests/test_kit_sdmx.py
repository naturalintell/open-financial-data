"""Unit tests for ofd.kit.sdmx: series keys, area listing and the per-area loop against a faked ``http``."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd import http
from ofd.kit import sdmx


class Pure(unittest.TestCase):
    def test_area_key(self):
        self.assertEqual(sdmx.area_key("AT", 4), ".AT..")
        self.assertEqual(sdmx.area_key("DE", 10), ".DE" + "." * 8)

    def test_areas_from_csv(self):
        text = "KEY,REF_AREA\nA,DE\nB,AT\nC,DE\nD,\n"
        self.assertEqual(sdmx.areas_from_csv(text), ["AT", "DE"])


class _Resp:
    def __init__(self, content):
        self.content = content
        self.truncated = False


class ByArea(unittest.TestCase):
    def test_list_areas_falls_back(self):
        with mock.patch.object(http, "get", side_effect=http.FetchError("x", 500)):
            self.assertEqual(sdmx.list_areas("api", ["U2"]), ["U2"])
        with mock.patch.object(http, "get", return_value=_Resp(b"KEY,OTHER\nA,1\n")):
            self.assertEqual(sdmx.list_areas("api", ["U2"]), ["U2"])

    def test_fetch_by_area_sample_skips_missing_areas(self):
        def fake(url, params=None, **kw):
            if params.get("detail"):
                return _Resp(b"KEY,REF_AREA\nA,AT\nB,BE\nC,DE\n")
            if "/.AT." in url:
                raise http.FetchError("none", 404)
            return _Resp(b"KEY,OBS\nk,1\nk,2\n")

        with tempfile.TemporaryDirectory() as d, mock.patch.object(http, "get", side_effect=fake):
            res = sdmx.fetch_by_area(d, 1, "https://e/BLS", 4, [], "bls")
            self.assertEqual([Path(f).name for f in res["files"]], ["bls_BE.csv"])
            self.assertEqual(res["records"], 2)
            self.assertIn("areas with data: 1", res["notes"])

    def test_full_run_skips_existing_files(self):
        calls = []

        def fake(url, params=None, **kw):
            calls.append(url)
            return _Resp(b"KEY\nk\n") if not params.get("detail") else _Resp(b"KEY,REF_AREA\nA,AT\n")

        with tempfile.TemporaryDirectory() as d, mock.patch.object(http, "get", side_effect=fake):
            (Path(d) / "bls_AT.csv").write_text("x")
            res = sdmx.fetch_by_area(d, None, "https://e/BLS", 4, [], "bls")
            self.assertEqual(len(res["files"]), 1)
            self.assertEqual(len(calls), 1)  # only the area listing


class Flows(unittest.TestCase):
    def test_truncated_body_is_cut_at_a_line_and_checked(self):
        resp = _Resp(b"KEY,V\nk,1\nk,2\nk,")
        resp.truncated = True
        with tempfile.TemporaryDirectory() as d, mock.patch.object(http, "get", return_value=resp):
            res = sdmx.fetch_flows(d, 1, "https://e/service/data/", ["EST"])
            self.assertEqual((Path(d) / "EST.csv").read_bytes(), b"KEY,V\nk,1\nk,2\n")
            self.assertEqual(res["records"], 2)

    def test_unexpected_body_raises(self):
        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.object(http, "get", return_value=_Resp(b"<html>")),
            self.assertRaises(RuntimeError),
        ):
            sdmx.fetch_flows(d, None, "https://e/service/data/", ["EST"])


if __name__ == "__main__":
    unittest.main()
