"""An interrupt ends every command as canceled, and its run is stored as canceled; no provider is called."""

import json
import contextlib
import io
import itertools
from types import SimpleNamespace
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


class CloseCancellationShapes(unittest.TestCase):
    def test_legacy_close_filters_and_wheel_cancellation_keep_their_distinct_contracts(
        self,
    ):
        """Each legacy discriminator independently suppresses close noise, even without the wheel's code.

        The wheel rejects auth cancellation; changing this filter to canceled()
        alone would change outcomes for injected and legacy close errors.
        """
        run = SimpleNamespace(
            run_id={"value": "controlled-run"},
            identity={"value": {}},
            cancel=lambda: None,
        )
        args = SimpleNamespace(cmd="quality", project="fixture", repository_root=".")
        for code, ident, category, prefix in itertools.product(
            ("DECIDR.ERROR", "CANCELED"),
            (None, "decision.cancelled"),
            (None, "cancelled", "auth"),
            (False, True),
        ):
            with self.subTest(code=code, ident=ident, category=category, prefix=prefix):
                error = jj.ClientError(
                    code,
                    "decision.cancelled: stopped" if prefix else "stopped",
                    data={"id": ident, "category": category},
                )
                legacy = (
                    code == "CANCELED"
                    or ident == "decision.cancelled"
                    or category == "cancelled"
                    or prefix
                )
                self.assertEqual(
                    jj.decidr_client.canceled([error]),
                    code == "CANCELED" and category != "auth",
                )
                with (
                    mock.patch.object(
                        jj.decidr_client,
                        "open_run",
                        return_value={"ok": True, "value": run},
                    ),
                    mock.patch.object(
                        jj.decidr_client,
                        "close_run",
                        return_value={"ok": False, "error": error},
                    ),
                    mock.patch.object(
                        jev_store, "open_tables", return_value=jj.Ok(None)
                    ),
                    mock.patch.object(
                        jev_store, "insert_run", return_value=jj.Ok(None)
                    ),
                ):
                    got = jj.on_run(
                        args, "controlled", lambda _live: jj.Ok(("value", {}))
                    )
                self.assertEqual(got.ok, legacy)
                if not legacy:
                    self.assertIs(got.error, error)
                with (
                    mock.patch.object(
                        jj.decidr_client,
                        "open_run",
                        return_value={"ok": True, "value": run},
                    ),
                    mock.patch.object(
                        jj.decidr_client, "close_run", return_value={"ok": True}
                    ),
                    mock.patch.object(
                        jev_store, "open_tables", return_value=jj.Ok(None)
                    ),
                    mock.patch.object(
                        jev_store, "insert_run", return_value=jj.Err(error)
                    ),
                    self.assertRaises(KeyboardInterrupt) as interrupted,
                ):
                    jj.on_run(
                        args, "controlled", mock.Mock(side_effect=KeyboardInterrupt)
                    )
                self.assertEqual(interrupted.exception.args, () if legacy else (error,))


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
            live.release_mock_calls(jj.walk_tree, jj.judge_batch, jj.compare_summary)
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

    def late_failures(self, argv, reply):
        """The command when neither its run row nor the end of its Run can be written:
        (exit code, stdout, stderr)."""
        close = jj.decidr_client.close_run

        def refuse_close(run):
            close(run)
            return {"ok": False, "error": jj.ClientError("DECIDR.ERROR", "not closed")}

        refused = jj.Err(jj.ClientError("DECIDR.STORAGE", "not recorded"))
        out, err = io.StringIO(), io.StringIO()
        with (
            Loopback(reply) as live,
            mock.patch.object(jj.decidr_client, "close_run", refuse_close),
            mock.patch.object(jev_store, "insert_run", return_value=refused),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            live.release_mock_calls(jev_store.insert_run, jj.walk_tree)
            code = jj.main(argv)
        return code, out.getvalue(), err.getvalue()

    LATE = ["DECIDR.STORAGE: not recorded", "DECIDR.ERROR: not closed"]

    def test_a_failure_to_end_a_failed_run_is_a_cause_of_the_first_error(self):
        argv = ["quality", "--adr", "ADR-T-0001", "--index", self.index]
        code, out, err = self.late_failures(argv, lambda _body: (401, {"error": "no"}))
        envelope = json.loads(out)
        self.assertEqual(
            (code, envelope["error"]["code"], err), (2, "AUTH.CREDENTIALS", "")
        )
        self.assertEqual(envelope["data"]["causes"], self.LATE)

    def test_a_failure_to_end_an_interrupted_run_leaves_it_canceled(self):
        argv = ["quality", "--adr", "ADR-T-0001", "--index", self.index]
        with mock.patch.object(jj, "walk_tree", side_effect=KeyboardInterrupt):
            code, out, err = self.late_failures(argv, lambda _body: {})
        envelope = json.loads(out)
        self.assertEqual((code, envelope["error"]["code"], err), (130, "CANCELED", ""))
        self.assertEqual(envelope["data"], {"causes": self.LATE})

    def test_a_failure_to_end_a_batch_with_a_failed_request_keeps_its_error(self):
        lines = batch_helpers.jsonl(batch_helpers.BatchTests.LINES[1:])
        argv = ["batch", "--input", write(self.root, "input.jsonl", lines)]
        code, out, err = self.late_failures(argv, lambda _body: (401, {"error": "no"}))
        (line,) = map(json.loads, out.splitlines())
        (envelope,) = map(json.loads, err.splitlines())
        self.assertEqual(
            (code, line["error"]["code"], envelope["error"]["code"]),
            (2, "AUTH.CREDENTIALS", "AUTH.CREDENTIALS"),
        )
        self.assertEqual(envelope["data"], {"causes": self.LATE})

    def test_a_failure_to_end_a_run_that_worked_is_the_error(self):
        argv = ["quality", "--adr", "ADR-T-0001", "--index", self.index]
        reply = served({"*": tree_answers("quality-adr.json")})
        code, out, err = self.late_failures(argv, reply)
        envelope = json.loads(out)
        self.assertEqual(
            (code, envelope["error"]["code"], err), (2, "DECIDR.STORAGE", "")
        )
        self.assertEqual(envelope["data"]["causes"], self.LATE[1:])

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
