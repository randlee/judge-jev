"""Run artifacts carry no machine paths.

1. Every committed file under .sc/ and site/examples/ (from ``git ls-files``) is
   scanned for absolute user or machine paths (/Users/, /home/, /private/, a
   Windows drive path); any hit fails.
2. ``judge_jev_paths.portable_path``, the writer used for the tree and index
   paths in run JSON, emits root-relative POSIX paths and a fixed
   ``<outside-root>/`` marker for anything outside the working root.
"""

import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import test_remote_judge_setting  # noqa: F401  (puts scripts/ on sys.path)
import judge_jev_paths as paths  # noqa: E402
import test_drift
import test_quality
from jev_support import read_log
from layout_support import PLUGIN
from test_jev_judge import answer, write

REPO = PLUGIN.parents[1]
SCANNED = (".sc", "site/examples")
ABSOLUTE = re.compile(
    r"/Users/|/home/|/private/|/var/folders|/root/|/Volumes/|/mnt/"
    r"|\b[A-Za-z]:/|\b[A-Za-z]:\\\\|\b[A-Za-z]:\\(?![\\\"nrtu])"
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
            "/var/folders/3q/T/a",
            "/root/a",
            "/Volumes/disk/a",
            "/mnt/c/a",
            "C:/Users/x",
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


def _assert_portable(case, text, root):
    case.assertNotIn(str(root), text)
    case.assertNotIn(str(Path(root).resolve()), text)
    case.assertIsNone(ABSOLUTE.search(text), text[:2000])


class QualityWriterEndToEnd(test_quality.QualityCase):
    """``quality --answers-file`` with an absolute index and tree inside the repository root."""

    TREE = test_quality.TreeOverride.TREE

    def test_logged_events_and_result_hold_only_relative_paths(self):
        tree = write(self.d, "variant.json", self.TREE)
        self.assertTrue(Path(tree).is_absolute() and Path(self.index).is_absolute())
        code, out = self.quality(
            "--req",
            "REQ-T-0001",
            "--questions",
            tree,
            "--repository-root",
            str(self.d),
            answers={"w1": {"q1": answer("no")}},
        )
        self.assertEqual(code, 0, out)
        (data,) = out["data"]["results"]
        self.assertEqual(data["tree"]["path"], "variant.json")
        self.assertEqual(data["record"]["source"], {"raptor_index": "index.json"})
        events = read_log(self.d / "logs")
        self.assertTrue(events, "quality wrote no log events")
        _assert_portable(self, json.dumps(events) + json.dumps(data), self.d)


class DriftWriterEndToEnd(test_drift.DriftCase):
    """``drift --answers-file`` with absolute old and new indexes inside the repository root."""

    def test_logged_events_hold_only_relative_paths(self):
        self.assertTrue(Path(self.old).is_absolute())
        code, out = self.drift(
            "--req",
            "REQ-T-0001",
            "--controls",
            "0",
            "--repository-root",
            str(self.d),
            answers={"REQ-T-0001/drift": test_drift.answers(2, keep=[1])},
        )
        self.assertEqual(code, 0, out)
        events = read_log(self.d / "logs")
        indexed = [e for e in events if "old_index" in json.dumps(e)]
        self.assertTrue(indexed, "drift logged no event naming its indexes")
        fields = [e.get("fields", {}) for e in indexed]
        self.assertTrue(
            any(
                f.get("old_index") == "old.json" and f.get("new_index") == "new.json"
                for f in fields
            ),
            fields[:1],
        )
        _assert_portable(self, json.dumps(events), self.d)


if __name__ == "__main__":
    unittest.main()
