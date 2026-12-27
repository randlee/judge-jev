"""Tests for the Result<T, E> helpers and how expected failures propagate through the scripts.

Ported from plan-anchor's tests/sc-plan-anchor/test_result.py. result.py is the shared discriminated
union (Ok / Err, ToolError, err). The scripts return Err for every expected failure; only their CLI
boundary turns an Err into a JSON envelope and an exit code. Standard library only.
"""

import contextlib
import dataclasses
import io
import json
import unittest
from unittest import mock

from jev_support import Loopback  # noqa: F401 - renders the scripts and puts them on sys.path
from jev_support import compose_jobs

import jev_judge as jj  # noqa: E402
import judge_jev_settings as settings_mod  # noqa: E402
import result  # noqa: E402
from result import Err, Ok, ToolError, err  # noqa: E402

from test_jev_judge import STATEMENT, plan_answers  # noqa: E402


class ResultHelperTests(unittest.TestCase):
    def test_ok_and_err_are_discriminated_by_the_ok_literal(self):
        self.assertIs(Ok(1).ok, True)
        self.assertIs(Err("x").ok, False)
        self.assertEqual(Ok(1).value, 1)
        self.assertEqual(Err("x").error, "x")
        self.assertNotIsInstance(Ok(1), Err)
        self.assertNotIsInstance(Err("x"), Ok)

    def test_variants_are_frozen_value_objects(self):
        self.assertEqual(Ok([1]), Ok([1]))
        self.assertNotEqual(Ok(1), Err(1))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            Ok(1).value = 2
        with self.assertRaises(TypeError):
            Ok(1, ok=False)  # the discriminant is not settable

    def test_tool_error_envelope_and_err_helper(self):
        made = err("CODE.X", "went wrong", "do this", {"k": 1})
        self.assertIsInstance(made, Err)
        self.assertEqual(
            made.error, ToolError("CODE.X", "went wrong", "do this", {"k": 1})
        )
        self.assertEqual(
            list(made.error.to_json().items()),
            [
                ("code", "CODE.X"),
                ("message", "went wrong"),
                ("recoverable", False),
                ("suggested_action", "do this"),
            ],
        )
        self.assertIsNone(err("C", "m").error.to_json()["suggested_action"])

    def test_scripts_share_one_result_module(self):
        for module in (settings_mod, jj):
            self.assertIs(module.Ok, result.Ok)
            self.assertIs(module.Err, result.Err)

    def test_run_main_turns_an_interrupt_into_the_canceled_envelope(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = result.run_main(mock.Mock(side_effect=KeyboardInterrupt))
        self.assertEqual(code, result.CANCELED_EXIT)
        self.assertEqual(json.loads(buf.getvalue()), result.canceled_envelope())
        self.assertEqual(json.loads(buf.getvalue()), jj.canceled_envelope())
        buf = io.StringIO()
        with (
            mock.patch.object(jj, "_main", side_effect=KeyboardInterrupt),
            contextlib.redirect_stdout(buf),
        ):
            self.assertEqual(jj.main([]), result.CANCELED_EXIT)
        self.assertEqual(json.loads(buf.getvalue()), result.canceled_envelope())


class ScriptErrValueTests(unittest.TestCase):
    """Expected failures come back as Err values, not exceptions."""

    def test_jev_judge(self):
        missing = jj.load_json("/nonexistent/x.json", "thing")
        self.assertEqual(
            (missing.error.code, missing.error.message),
            ("INPUT.MISSING", "thing not found: '/nonexistent/x.json'"),
        )

    def test_shared_error_is_carried_in_result_and_can_be_raised(self):
        self.assertTrue(issubclass(jj.ClientError, BaseException))
        e = jj.ClientError("C.X", "msg", retryable=True, action="act")
        self.assertEqual(str(e), "msg")
        self.assertEqual(
            jj.fail("C.X", "msg").error.to_json()["error"]["message"], "msg"
        )


class JevPropagationTests(unittest.TestCase):
    """A single client result travels into the batch line, with the attempt count of the wheel's record."""

    LINE = {
        "item": {
            "id": "ex-42",
            "title": "",
            "text": "Sprint 2 copies the legacy runtime crates.",
        },
        "anchor": {"id": "ANC-001", "statement": STATEMENT},
    }

    def lines(self):
        base = jj.load_question_set("plan").value
        questions = [{"candidate_id": "cur", "questions": base.questions}]
        return [{**self.LINE, "questions": questions}]

    settings = jj.BatchSettings("plan", "m", 1, "p", 0.6, 1.0, 1, False)

    def run_job(self, error):
        """The one Outcome of a live batch whose wheel record is ``error``, and how many batches were sent."""
        record = {
            "ok": False,
            "error": error,
            "attempts": error.attempts,
            "position": 0,
            "line": None,
        }

        def send(_run, _requests, **kwargs):
            kwargs["on_result"](record)
            return {"ok": True, "value": [record]}

        with mock.patch.object(
            jj.decidr_client, "call_batch_results", side_effect=send
        ) as called:
            live = jj.Live(mock.Mock(), "r", {"repo": "r", "project": "p"}, None)
            (outcome,) = jj.judge_jobs(
                compose_jobs(self.lines(), self.settings), self.settings, None, live
            ).value
        return outcome, called.call_count

    def fixture_job(self, *attempts):
        (outcome,) = jj.judge_jobs(
            compose_jobs(self.lines(), self.settings),
            self.settings,
            {"cur": list(attempts)},
            None,
        ).value
        return outcome

    def test_non_transient_err_is_recorded_once(self):
        got, calls = self.run_job(
            jj.ClientError("DECIDR.VALIDATION", "typed validation error", attempts=1)
        )
        self.assertEqual(
            (got.line["ok"], got.line["error"]["code"], got.attempts, calls),
            (False, "DECIDR.VALIDATION", 1, 1),
        )

    def test_auth_failure_is_the_lines_error(self):
        refused = jj.ClientError("AUTH.CREDENTIALS", "Jev HTTP 401", status=401)
        got, calls = self.run_job(refused)
        self.assertEqual((got.line["error"]["code"], calls), ("AUTH.CREDENTIALS", 1))

    def test_batch_preserves_wheel_message_and_action(self):
        message = "Rust error " + "x" * 5000
        got, _calls = self.run_job(
            jj.ClientError(
                "DECIDR.NETWORK", message, action="Rust recovery", attempts=2
            )
        )
        self.assertEqual(got.line["error"]["message"], message)
        self.assertEqual(got.line["error"]["action"], "Rust recovery")

    def test_stream_summary_preserves_wheel_message_and_action(self):
        failed = [
            {
                "request_id": "r1",
                "error": {
                    "code": "DECIDR.NETWORK",
                    "message": "Rust failure",
                    "category": "network",
                    "recoverable": True,
                    "action": "Rust recovery",
                },
            }
        ]
        args = mock.Mock(format="json")
        args.func.return_value = jj.Ok(jj.StreamedResult(failed))
        parser = mock.Mock()
        parser.parse_args.return_value = args
        stderr = io.StringIO()
        with (
            mock.patch.object(jj, "build_parser", return_value=parser),
            contextlib.redirect_stderr(stderr),
        ):
            self.assertEqual(jj.main([]), 2)
        error = json.loads(stderr.getvalue())["error"]
        self.assertIn("Rust failure", error["message"])
        self.assertEqual(error["suggested_action"], "Rust recovery")

    def test_attempts_come_from_the_wheel_record(self):
        down = jj.ClientError("DECIDR.NETWORK", "down", retryable=True, attempts=4)
        got, calls = self.run_job(down)
        self.assertEqual(
            (got.line["ok"], got.line["error"]["code"], calls, got.attempts),
            (False, "DECIDR.NETWORK", 1, 4),
        )
        self.assertEqual(got.line["error"]["attempts"], 4)

    def test_controlled_fixture_sequence_falls_back_after_a_transient_failure(self):
        for code in ("DECIDR.NETWORK", "DECIDR.OVERLOADED"):
            with self.subTest(code=code):
                got = self.fixture_job({"__error__": code}, plan_answers())
                self.assertEqual(
                    (got.line["ok"], got.line["error"], got.attempts), (True, None, 2)
                )
        got = self.fixture_job({"__error__": "DECIDR.VALIDATION"}, plan_answers())
        self.assertEqual(
            (got.line["ok"], got.line["error"]["code"], got.attempts),
            (False, "DECIDR.VALIDATION", 1),
        )

    def test_context_error_metadata_reaches_the_batch_result(self):
        got, calls = self.run_job(
            jj.ClientError(
                "DECIDR.CONTEXT_EXCEEDED",
                "context exceeded",
                True,
                "Shorten the evidence.",
                retry_after_ms=1200,
                attempts=3,
            )
        )
        error = got.line["error"]
        self.assertEqual(
            (error["code"], error["recoverable"], got.attempts, calls),
            ("DECIDR.CONTEXT_EXCEEDED", True, 3, 1),
        )
        self.assertEqual(error["action"], "Shorten the evidence.")

    def test_auth_error_redaction_applies_to_batch_result(self):
        got, calls = self.run_job(
            jj.ClientError(
                "AUTH.CREDENTIALS",
                "Bearer secret-token",
                action="Check credentials.",
                attempts=1,
            )
        )
        self.assertEqual((got.line["error"]["code"], calls), ("AUTH.CREDENTIALS", 1))
        self.assertNotIn("secret-token", json.dumps(jj.redact_sensitive(got.line)))

    def test_a_result_the_wheel_refused_remains_typed_in_batch(self):
        for code in ("DECIDR.INVALID_RESULT", "DECIDR.RESPONSE_INVALID"):
            got, calls = self.run_job(jj.ClientError(code, "refused", True))
            self.assertEqual(
                (got.line["ok"], got.line["error"]["code"], calls), (False, code, 1)
            )

    def test_valid_ok_response_is_the_outcomes_answer(self):
        with Loopback(lambda _body: plan_answers()):

            def judge(live):
                return jj.Ok(
                    (
                        jj.judge_jobs(
                            compose_jobs(self.lines(), self.settings),
                            self.settings,
                            None,
                            live,
                        ),
                        {},
                    )
                )

            args = mock.Mock(cmd="batch", project=None, repository_root=".")
            (got,) = jj.on_run(args, "the item", judge).value.value
        self.assertEqual(
            (got.line["ok"], got.line["verdict"], got.line["leaning"], got.model),
            (True, "satisfied", "satisfied", Loopback.model),
        )
        self.assertEqual(jj.decidr_client.json_answers(got.answers), plan_answers())

    def run_main(self, argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = jj.main(argv)
        return code, json.loads(buf.getvalue())

    def test_main_emits_an_err_as_the_envelope_and_exits_2(self):
        code, out = self.run_main(["batch", "--input", "/nonexistent/in.jsonl"])
        self.assertEqual(code, 2)
        self.assertEqual(set(out), {"success", "data", "error"})
        self.assertEqual(
            (out["success"], out["error"]["code"]), (False, "INPUT.MISSING")
        )

    def test_main_reports_an_unexpected_exception_as_script_internal(self):
        with mock.patch.object(
            jj, "read_request_lines", side_effect=RuntimeError("boom")
        ):
            code, out = self.run_main(["batch", "--input", "x"])
        self.assertEqual(
            (code, out["error"]["code"], out["error"]["message"]),
            (2, "SCRIPT.INTERNAL", "RuntimeError: boom"),
        )


if __name__ == "__main__":
    unittest.main()
