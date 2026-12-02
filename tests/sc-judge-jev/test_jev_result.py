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

from jev_support import SCRIPTS  # noqa: F401 - renders the scripts and puts them on sys.path
import jev_judge as jj  # noqa: E402
import judge_jev_settings as settings_mod  # noqa: E402
import result  # noqa: E402
from result import Err, Ok, ToolError, err  # noqa: E402

from test_jev_judge import STATEMENT, plan_answers, wheel_record  # noqa: E402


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
    """A single client result travels into the batch line with retry counts from typed wheel detail."""

    def job(self):
        settings = jj.BatchSettings("plan", "m", 1, "p", 0.6, 1.0, 1, 24000, False)
        base = jj.load_question_set("plan").value
        line = {
            "item": {
                "id": "ex-42",
                "title": "",
                "text": "Sprint 2 copies the legacy runtime crates.",
            },
            "anchor": {"id": "ANC-001", "statement": STATEMENT},
            "questions": [{"candidate_id": "cur", "questions": base.questions}],
        }
        return jj.batch_jobs(line, 1, settings, base.roles).value[0], settings

    def run_job(self, transport_result):
        job, settings = self.job()
        record = (
            {
                "ok": False,
                "error": transport_result.error,
                "attempts": transport_result.error.attempts,
                "position": 0,
                "line": None,
            }
            if isinstance(transport_result, Err)
            else wheel_record((json.dumps({"response": transport_result.value}), None))
        )

        def send(_requests, **kwargs):
            kwargs["on_result"](record)
            return {"ok": True, "value": [record]}

        with (
            mock.patch.object(jj, "batch_jobs", return_value=jj.Ok([job])),
            mock.patch.object(jj, "log_result_line", return_value=jj.Ok(None)),
            mock.patch.object(
                jj.decidr_client, "call_batch_results", side_effect=send
            ) as called,
        ):
            log = mock.Mock()
            log.event.return_value = jj.Ok(None)
            line = jj._live_batch_results([{}], settings, log, False).value[0]
        return line, called.call_count

    def test_non_transient_err_is_recorded_once(self):
        line, calls = self.run_job(
            Err(jj.ClientError("DECIDR.VALIDATION", "typed validation error"))
        )
        self.assertEqual(
            (
                line["ok"],
                line["error"]["code"],
                line["retry_count"],
                line["attempts"],
                calls,
            ),
            (False, "DECIDR.VALIDATION", 0, [], 1),
        )

    def test_abort_code_stops_the_batch(self):
        refused = jj.ClientError("AUTH.CREDENTIALS", "Jev HTTP 401", status=401)
        line, calls = self.run_job(Err(refused))
        self.assertEqual((line["error"]["code"], calls), ("AUTH.CREDENTIALS", 1))

    def test_batch_preserves_wheel_message_and_action(self):
        message = "Rust error " + "x" * 5000
        error = jj.ClientError(
            "DECIDR.NETWORK", message, action="Rust recovery", attempts=2
        )
        line, calls = self.run_job(Err(error))
        self.assertEqual(calls, 1)
        self.assertEqual(line["error"]["message"], message)
        self.assertEqual(line["error"]["suggested_action"], "Rust recovery")

    def test_stream_summary_preserves_wheel_message_and_action(self):
        failed = [
            {
                "request_id": "r1",
                "error": {
                    "code": "DECIDR.NETWORK",
                    "message": "Rust failure",
                    "recoverable": True,
                    "suggested_action": "Rust recovery",
                },
            }
        ]
        args = mock.Mock(format="json")
        args.func.return_value = jj.Ok(jj.StreamedResult(failed, 0))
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

    def test_retry_count_comes_from_the_wheel_error_detail(self):
        down = jj.ClientError("DECIDR.NETWORK", "down", retryable=True)
        down.attempts = 4
        line, calls = self.run_job(Err(down))
        self.assertEqual(
            (
                line["ok"],
                line["error"]["code"],
                calls,
                line["retry_count"],
                line["attempts"],
            ),
            (False, "DECIDR.NETWORK", 1, 3, []),
        )

    def test_controlled_fixture_sequence_records_failure_then_fallback(self):
        job, settings = self.job()
        line = jj.run_batch_job(
            job, settings, {"cur": [{"__error__": "DECIDR.NETWORK"}, plan_answers()]}
        )
        self.assertEqual(
            (line["ok"], line["retry_count"], line["attempts"]),
            (
                True,
                1,
                [
                    {
                        "attempt": 1,
                        "ok": False,
                        "error": {
                            "code": "DECIDR.NETWORK",
                            "message": "fixture failure DECIDR.NETWORK",
                            "recoverable": True,
                        },
                    },
                    {"attempt": 2, "ok": True},
                ],
            ),
        )

    def test_controlled_fixture_accepts_shared_transient_codes(self):
        job, settings = self.job()
        line = jj.run_batch_job(
            job, settings, {"cur": [{"__error__": "DECIDR.OVERLOADED"}, plan_answers()]}
        )
        self.assertTrue(line["ok"])
        self.assertEqual(line["retry_count"], 1)
        self.assertEqual(line["attempts"][0]["error"]["code"], "DECIDR.OVERLOADED")

    def test_context_error_metadata_reaches_the_batch_result(self):
        error = jj.ClientError(
            "DECIDR.CONTEXT_EXCEEDED",
            "context exceeded",
            True,
            "Shorten the evidence.",
            retry_after_ms=1200,
            attempts=3,
        )
        line, calls = self.run_job(Err(error))
        self.assertEqual(
            (
                line["error"]["code"],
                line["error"]["recoverable"],
                line["retry_count"],
                calls,
            ),
            ("DECIDR.CONTEXT_EXCEEDED", True, 2, 1),
        )
        self.assertEqual(line["error"]["suggested_action"], "Shorten the evidence.")

    def test_auth_error_redaction_applies_to_batch_result(self):
        error = jj.ClientError(
            "AUTH.CREDENTIALS",
            "Bearer secret-token",
            action="Check credentials.",
            attempts=1,
        )
        line, calls = self.run_job(Err(error))
        self.assertEqual((line["error"]["code"], calls), ("AUTH.CREDENTIALS", 1))
        self.assertNotIn("secret-token", json.dumps(jj.redact_sensitive(line)))

    def test_invalid_result_remains_typed_in_batch(self):
        line, calls = self.run_job(
            Err(jj.ClientError("DECIDR.INVALID_RESULT", "invalid JSON"))
        )
        self.assertEqual((line["error"]["code"], calls), ("DECIDR.INVALID_RESULT", 1))

    def test_shared_invalid_response_record_is_preserved(self):
        line, calls = self.run_job(
            Err(
                jj.ClientError(
                    "DECIDR.RESPONSE_INVALID", "Rust rejected the response", True
                )
            )
        )
        self.assertEqual(
            (line["ok"], line["error"]["code"], calls),
            (False, "DECIDR.RESPONSE_INVALID", 1),
        )

    def test_valid_ok_response_is_the_line_answer(self):
        line, calls = self.run_job(Ok({"model": "jev-x", "answers": plan_answers()}))
        self.assertEqual(
            (
                line["ok"],
                line["verdict"],
                line["leaning"],
                line["model_answered"],
                calls,
            ),
            (True, "satisfied", "satisfied", "jev-x", 1),
        )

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
