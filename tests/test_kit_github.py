"""Unit tests for ofd.kit.github: tarball filtering and extraction, no network."""

import io
import tarfile
import tempfile
import unittest
from pathlib import Path

import tests  # noqa: F401  (puts src/ on sys.path when run as `discover -s tests`)
from ofd.kit import github


def make_tarball(path, members, truncate=None):
    """Write a tar.gz with ``members`` = [(name, bytes)]; optionally cut the file to ``truncate`` bytes."""
    with tarfile.open(path, "w:gz") as tf:
        for name, data in members:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    if truncate is not None:
        raw = Path(path).read_bytes()
        Path(path).write_bytes(raw[:truncate])


class PureFunctions(unittest.TestCase):
    def test_tarball_url(self):
        self.assertEqual(github.tarball_url("a/b"), "https://codeload.github.com/a/b/tar.gz/HEAD")
        self.assertEqual(github.tarball_url("a/b", "refs/heads/lists"), "https://codeload.github.com/a/b/tar.gz/refs/heads/lists")

    def test_repo_relpath_strips_top_folder(self):
        self.assertEqual(github.repo_relpath("repo-abc123/doc/a.md"), "doc/a.md")
        self.assertEqual(github.repo_relpath("README.md"), "README.md")

    def test_repo_relpath_refuses_traversal(self):
        self.assertIsNone(github.repo_relpath("repo/../../etc/passwd"))
        self.assertIsNone(github.repo_relpath("repo//etc/passwd"))
        self.assertIsNone(github.repo_relpath("repo/a/../../b"))
        self.assertIsNone(github.repo_relpath("repo/..\\evil"))
        self.assertEqual(github.repo_relpath("repo/a..b/c.md"), "a..b/c.md")

    def test_repo_relpath_refuses_absolute_and_drive_prefixed_paths(self):
        for name in ("repo/C:/x", "repo/C:x", "repo/c:\\x", "C:/x", "C:x", "/abs/path", "\\share\\x", "repo//abs", "repo/\\abs"):
            self.assertIsNone(github.repo_relpath(name), name)
        self.assertEqual(github.repo_relpath("repo/dir/a:b.md"), "dir/a:b.md")

    def test_strip_data_uris(self):
        blob = b"x ![](data:image/png;base64," + b"A" * 300 + b") y"
        self.assertEqual(github.strip_data_uris(blob), b"x ![]([inline image removed]) y")
        short = b"data:image/png;base64,AAAA"
        self.assertEqual(github.strip_data_uris(short), short)


class ExtractTarball(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.tar = self.tmp / "r.tar.gz"
        self.dest = self.tmp / "out"

    def test_filters_by_prefix_extension_exclude_and_size(self):
        make_tarball(
            self.tar,
            [
                ("r-1/doc/a.md", b"alpha"),
                ("r-1/doc/B.MD", b"beta"),
                ("r-1/doc/c.txt", b"nope"),
                ("r-1/src/d.md", b"nope"),
                ("r-1/doc/i18n/e.md", b"nope"),
                ("r-1/doc/big.md", b"x" * 100),
            ],
        )
        got = github.extract_tarball(self.tar, ["doc/"], [".md"], 50, ["i18n/"], self.dest)
        self.assertEqual(sorted(got), [("doc/B.MD", 4), ("doc/a.md", 5)])
        self.assertEqual((self.dest / "doc" / "a.md").read_bytes(), b"alpha")
        self.assertFalse((self.dest / "src").exists())

    def test_empty_prefix_matches_everything(self):
        make_tarball(self.tar, [("r/x/y.md", b"1"), ("r/z.md", b"2")])
        got = github.extract_tarball(self.tar, ("",), (".md",), 10, (), self.dest)
        self.assertEqual(sorted(p for p, _ in got), ["x/y.md", "z.md"])

    def test_path_traversal_member_is_refused(self):
        make_tarball(self.tar, [("r/../../evil.md", b"bad"), ("r/ok.md", b"good")])
        got = github.extract_tarball(self.tar, ("",), (".md",), 10, (), self.dest)
        self.assertEqual(got, [("ok.md", 4)])
        self.assertFalse((self.tmp / "evil.md").exists())
        self.assertFalse((self.tmp.parent / "evil.md").exists())

    def test_inline_images_removed_from_markdown_only(self):
        uri = b"data:image/png;base64," + b"A" * 300
        make_tarball(self.tar, [("r/a.md", b"![](" + uri + b")"), ("r/b.json", uri)])
        github.extract_tarball(self.tar, ("",), (".md", ".json"), 10_000, (), self.dest)
        self.assertEqual((self.dest / "a.md").read_bytes(), b"![]([inline image removed])")
        self.assertEqual((self.dest / "b.json").read_bytes(), uri)

    def test_limit_stops_after_n_files(self):
        make_tarball(self.tar, [("r/%d.md" % i, b"x") for i in range(5)])
        got = github.extract_tarball(self.tar, ("",), (".md",), 10, (), self.dest, limit=2)
        self.assertEqual(len(got), 2)

    def test_truncated_archive_is_tolerated_in_sample_mode_only(self):
        members = [("r/%d.md" % i, bytes(range(256)) * 400) for i in range(20)]
        make_tarball(self.tar, members, truncate=3000)
        got = github.extract_tarball(self.tar, ("",), (".md",), 10**7, (), self.dest, limit=100)
        self.assertLess(len(got), 20)
        with self.assertRaises((EOFError, tarfile.ReadError)):
            github.extract_tarball(self.tar, ("",), (".md",), 10**7, (), self.tmp / "full", limit=None)


if __name__ == "__main__":
    unittest.main()
