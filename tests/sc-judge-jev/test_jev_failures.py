"""An interrupt ends every command as canceled, and its run is stored as canceled; no provider is called."""

import json
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jev_support import Loopback, served
import jev_judge as jj  # noqa: E402
import jev_store  # noqa: E402
import judge_jev_settings as settings  # noqa: E402
from result import run_main  # noqa: E402
from test_jev_judge import run_cli, write  # noqa: E402
import test_jev_batch as batch_helpers  # noqa: E402
from test_quality import INDEX, tree_answers  # noqa: E402
from test_definitions import ADR, definition, iri, ttl  # noqa: E402
from test_drift import OLD, NEW  # noqa: E402


class Interrupts(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.index = write(self.root, "index.json", INDEX)

    def assert_canceled(self, result):
        code, output = result
        self.assertEqual(code, 130)
        self.assertEqual(
            (output["success"], output["data"], output["error"]["code"]),
            (False, None, "CANCELED"),
        )

    def assert_canceled_run(self, argv, verdicts=0):
        """The command is canceled, and the tables say so: one canceled run holding ``verdicts`` rows."""
        with Loopback(served({"*": tree_answers("quality-adr.json")})) as live:
            self.assert_canceled(run_cli(argv))
            self.assertEqual(
                live.rows("SELECT status, summary_json FROM judge_jev_runs"),
                [["canceled", "{}"]],
            )
            self.assertEqual(
                live.rows("SELECT count(*) FROM judge_jev_results"), [[verdicts]]
            )
            ((run_id, mode),) = live.rows("SELECT run_id, mode FROM runs")
            refused = jev_store.complete_run(run_id, mode)
        self.assertEqual(refused.error.code, "INPUT.RUN_FAILED")

    def test_judge_input_interrupt_returns_canceled(self):
        with mock.patch.object(jj, "read_request_lines", side_effect=KeyboardInterrupt):
            self.assert_canceled(
                run_cli(["batch", "--input", "input.jsonl", "--dry-run"])
            )

    def test_settings_input_interrupt_returns_canceled(self):
        output = io.StringIO()
        with (
            mock.patch.object(settings, "show", side_effect=KeyboardInterrupt),
            contextlib.redirect_stdout(output),
        ):
            code = run_main(lambda: settings.main(["show"]))
        envelope = json.loads(output.getvalue())
        self.assertEqual(
            (code, envelope["success"], envelope["data"], envelope["error"]["code"]),
            (130, False, None, "CANCELED"),
        )

    def test_an_interrupted_batch_is_a_canceled_run(self):
        source = write(
            self.root,
            "input.jsonl",
            batch_helpers.jsonl(batch_helpers.BatchTests.LINES),
        )
        with mock.patch.object(jj, "judge_batch", side_effect=KeyboardInterrupt):
            self.assert_canceled_run(["batch", "--input", source])

    def test_an_interrupted_drift_is_a_canceled_run(self):
        old = write(self.root, "old.json", OLD)
        new = write(self.root, "new.json", NEW)
        with mock.patch.object(jj, "judge_batch", side_effect=KeyboardInterrupt):
            self.assert_canceled_run(
                ["drift", "--old-index", old, "--new-index", new]
                + ["--req", "REQ-T-0001", "--controls", "0"]
            )

    def test_an_interrupted_quality_is_a_canceled_run(self):
        with mock.patch.object(jj, "walk_tree", side_effect=KeyboardInterrupt):
            self.assert_canceled_run(
                ["quality", "--adr", "ADR-T-0001", "--index", self.index]
            )

    def compare(self):
        defs = write(
            self.root,
            "defs.ttl",
            ttl(definition("fast", "fast", "Under 5 s.", "docs/r.md", (ADR, None))),
        )
        return ["compare-definition", "--adr", "ADR-T-0001", "--index", self.index] + [
            "--definitions",
            defs,
            "--definition",
            iri("fast"),
        ]

    def test_a_comparison_interrupted_in_either_arm_is_a_canceled_run(self):
        real = jj.walk_tree
        for finished in (0, 1):
            left = iter(range(finished))

            def walk(*args):
                if next(left, None) is None:
                    raise KeyboardInterrupt
                return real(*args)

            with (
                self.subTest(finished=finished),
                mock.patch.object(jj, "walk_tree", side_effect=walk),
            ):
                self.assert_canceled_run(self.compare(), verdicts=finished)

    def test_a_comparison_interrupted_after_both_arms_is_a_canceled_run(self):
        with mock.patch.object(jj, "compare_summary", side_effect=KeyboardInterrupt):
            self.assert_canceled_run(self.compare(), verdicts=2)


if __name__ == "__main__":
    unittest.main()
