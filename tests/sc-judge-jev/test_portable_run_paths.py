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
import jev_store  # noqa: E402
import judge_jev_paths as paths  # noqa: E402
import test_drift
import test_quality
from jev_support import Loopback, served
from layout_support import PLUGIN
from test_jev_judge import answer, run_cli, write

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
    """A stored ``quality`` run with an absolute index and tree inside the repository root."""

    TREE = test_quality.TreeOverride.TREE

    def test_the_stored_run_and_result_hold_only_relative_paths(self):
        tree = write(self.d, "variant.json", self.TREE)
        self.assertTrue(Path(tree).is_absolute() and Path(self.index).is_absolute())
        out, run = self.live(
            "--req",
            "REQ-T-0001",
            "--questions",
            tree,
            "--repository-root",
            str(self.d),
            answers={"w1": {"q1": answer("no")}},
        )
        (data,) = out["data"]["results"]
        self.assertEqual(data["tree"]["path"], "variant.json")
        self.assertEqual(data["record"]["source"], {"raptor_index": "index.json"})
        (row,) = run["results"]
        self.assertEqual(row["detail"]["refs"]["tree"]["path"], "variant.json")
        for session in row["sessions"]:
            session["answers"] = None  # typed objects, not text
        _assert_portable(self, json.dumps(run) + json.dumps(data), self.d)


class DriftWriterEndToEnd(test_drift.DriftCase):
    """A stored ``drift`` run with absolute old and new indexes inside the repository root."""

    def test_the_stored_run_holds_only_relative_paths(self):
        self.assertTrue(Path(self.old).is_absolute())
        with Loopback(served({"*": test_drift.answers(2, keep=[1])})):
            code, out = run_cli(
                ["drift", "--old-index", self.old, "--new-index", self.new]
                + ["--req", "REQ-T-0001", "--controls", "0"]
                + ["--question-set", "brief", "--repository-root", str(self.d)]
            )
            self.assertEqual(code, 0, out)
            run = jev_store.read_run(out["data"]["run_id"]).value
        self.assertEqual(
            (run["summary"]["old_index"], run["summary"]["new_index"]),
            ("old.json", "new.json"),
        )
        for session in run["results"][0]["sessions"]:
            session["answers"] = None  # typed objects, not text
        _assert_portable(self, json.dumps(run) + json.dumps(out), self.d)


if __name__ == "__main__":
    unittest.main()
