"""Run artifacts carry no machine paths.

1. Every committed file under .sc/ and site/examples/ (from ``git ls-files``) is
   scanned for absolute user or machine paths (/Users/, /home/, /private/, a
   Windows drive path); any hit fails.
2. ``judge_jev_paths.portable_path``, the writer used for the tree and index
   paths in run JSON, emits root-relative POSIX paths and a fixed
   ``<outside-root>/`` marker for anything outside the working root.
"""

import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import test_remote_judge_setting  # noqa: F401  (puts scripts/ on sys.path)
from layout_support import PLUGIN

import judge_jev_paths as paths  # noqa: E402

REPO = PLUGIN.parents[1]
SCANNED = (".sc", "site/examples")
ABSOLUTE = re.compile(
    r"/Users/|/home/|/private/|\b[A-Za-z]:\\\\|\b[A-Za-z]:\\(?![\\\"nrtu])"
)


class CommittedArtifactsTest(unittest.TestCase):
    def test_no_absolute_paths_in_committed_artifacts(self):
        listed = subprocess.run(
            ["git", "ls-files", "-z", "--", *SCANNED],
            cwd=REPO,
            capture_output=True,
            check=True,
        )
        files = [f for f in listed.stdout.decode("utf-8").split("\0") if f]
        self.assertTrue(files, "git ls-files found nothing to scan")
        hits = []
        for name in files:
            try:
                text = (REPO / name).read_text(encoding="utf-8")
            except (UnicodeDecodeError, FileNotFoundError):
                continue
            for lineno, line in enumerate(text.splitlines(), 1):
                if ABSOLUTE.search(line):
                    hits.append(f"{name}:{lineno}")
        self.assertEqual(hits, [], "absolute paths in committed files")

    def test_pattern_catches_each_form(self):
        for bad in (
            "/Users/x/a.json",
            "/home/x/a",
            "/private/tmp/a",
            "C:\\\\Users\\\\x",
            "C:\\Users\\x",
        ):
            self.assertRegex(bad, ABSOLUTE)
        self.assertNotRegex(
            ".codex/skills/judge-jev/assets/questions/quality-req.json", ABSOLUTE
        )


class PortablePathTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "repo"
        (self.root / "a").mkdir(parents=True)

    def test_absolute_inside_root_is_relative(self):
        got = paths.portable_path(str(self.root / "a" / "tree.json"), self.root)
        self.assertEqual(got, "a/tree.json")

    def test_relative_stays_relative(self):
        self.assertEqual(
            paths.portable_path("a/../a/tree.json", self.root), "a/tree.json"
        )

    def test_outside_root_is_marker(self):
        got = paths.portable_path(
            str(self.root.parent / "elsewhere" / "tree.ttl"), self.root
        )
        self.assertEqual(got, "<outside-root>/tree.ttl")

    def test_none_and_empty_unchanged(self):
        self.assertIsNone(paths.portable_path(None, self.root))
        self.assertEqual(paths.portable_path("", self.root), "")

    def test_working_root_falls_back_to_start(self):
        self.assertEqual(
            paths.working_root(self.root / "a", home=self.root.parent.parent),
            self.root / "a",
        )


if __name__ == "__main__":
    unittest.main()
