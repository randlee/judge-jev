"""`batch`, the low layer: JSONL request lines in, jev-batch-result/2 lines out on stdout and one row per line in the tables.

Ported from plan-anchor's tests/sc-plan-anchor/test_tournament.py (BatchTests). Answers come from
answers files or a loopback provider; Jev is never called. Ordering is driven by events, not sleeps.
"""

import contextlib
import io
import json
import os
import sys
import unittest
from unittest import mock
import tempfile
from pathlib import Path

from child_support import run_child
from jev_support import SCRIPTS, SKILL, Loopback, answering, sc_decidr
import jev_judge as jj  # noqa: E402

from test_jev_judge import (
    STATEMENT,
    answer,
    plan_answers,
    run_cli,
    write,
)  # noqa: E402

PLAN_QS = json.loads(
    (SKILL / "assets" / "questions" / "plan.json").read_text(encoding="utf-8")
)
ROLES = ("addressed", "contradicted", "relevant")
ANCHOR_STATE = {
    "id": "ANC-001",
    "statement": STATEMENT,
    "scope": "the runtime crates",
    "kind": "directive",
}


def question(role, n):
    return {
        "type": "choice",
        "instructions": f"Variant {n}: does `item.text` meet the {role} judgment for `anchor.statement`?",
        "criteria": {
            "yes": f"{role} holds ({n})",
            "no": f"{role} does not hold ({n})",
            "unclear": f"cannot tell ({n})",
        },
    }


def request_line(item_id, text, *cands, title=""):
    return {
        "item": {"id": item_id, "title": title, "text": text},
        "anchor": dict(ANCHOR_STATE),
        "questions": [{"candidate_id": c, "questions": qs} for c, qs in cands],
    }


def alt_set(n):
    return {role: question(role, n) for role in ROLES}


def jsonl(lines):
    return "".join(json.dumps(x) + "\n" for x in lines)


ROWS = (
    "SELECT seq, item_id, anchor_id, candidate_id, repeat, verdict, min_confidence, leaning, threshold, attempts, "
    "error_json, session_id, role FROM results LEFT JOIN result_sessions USING (run_id, seq) ORDER BY seq"
)


class BatchCase(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.d = Path(self.td.name)
        self.home = self.d / "sc-agent"
        self.enterContext(
            mock.patch.dict(os.environ, {"SC_AGENT_HOME": str(self.home)})
        )
        self.enterContext(mock.patch.object(jj.decidr_client, "_logger_handle", None))

    def put(self, name, value):
        return write(self.d, name, value)

    def batch(self, reply, lines, *extra):
        """``batch`` on a loopback provider: (exit code, result lines, stderr envelope or None, the Loopback)."""
        source = self.put("in.jsonl", jsonl(lines))
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
            Loopback(reply) as live,
        ):
            code = jj.main(["batch", "--input", source, *extra])
            self.rows = live.rows(ROWS)
            self.ended = live.rows("SELECT status, summary_json FROM result_runs")
        lines = [json.loads(raw) for raw in stdout.getvalue().splitlines()]
        summary = json.loads(stderr.getvalue()) if stderr.getvalue() else None
        return code, lines, summary, live


class BatchTests(BatchCase):
    """The low layer: JSONL request lines in, JSONL result lines out on stdout."""

    LINES = [
        request_line(
            "s1",
            "We copy the legacy crates.",
            ("cur", PLAN_QS["questions"]),
            ("alt", alt_set(1)),
            title="Sprint 1",
        ),
        request_line(
            "s3",
            "# Sprint 3\n\nCopy the legacy runtime crates.\n",
            ("cur", PLAN_QS["questions"]),
        ),
    ]
    FIXTURE = {
        "s1/cur": plan_answers(),
        "s1/alt/r2": plan_answers(comp="no"),
        "alt": plan_answers(),
        "*": plan_answers(conf="yes"),
    }

    def subprocess_batch(self, *extra, stdin=None):
        """The rendered script as a separate process: stdout bytes exactly as a caller sees them."""
        argv = [
            sys.executable,
            str(SCRIPTS / "jev_judge.py"),
            "batch",
            "--answers-file",
            self.put("answers.json", self.FIXTURE),
            "--repeat",
            "2",
            "--request-prefix",
            "run-7",
            *extra,
        ]
        return run_child(argv, input=stdin, cwd=str(self.d))

    @staticmethod
    def parsed(stdout):
        return [json.loads(x) for x in stdout.decode("utf-8").splitlines()]

    def test_lines_are_keyed_by_id_with_verdicts(self):
        proc = self.subprocess_batch("--input", self.put("in.jsonl", jsonl(self.LINES)))
        self.assertEqual((proc.returncode, proc.stderr), (0, b""))
        lines = self.parsed(proc.stdout)
        self.assertEqual(
            {x["request_id"].removeprefix("run-7/"): x["verdict"] for x in lines},
            {
                "s1/ANC-001/cur/r1": "satisfied",
                "s1/ANC-001/cur/r2": "satisfied",
                "s1/ANC-001/alt/r1": "satisfied",
                "s1/ANC-001/alt/r2": "not_addressed",
                "s3/ANC-001/cur/r1": "contradicted",
                "s3/ANC-001/cur/r2": "contradicted",
            },
        )
        # answers read from a file came from no session
        self.assertEqual(
            {(x["ok"], x["run_id"], x["session_id"]) for x in lines},
            {(True, None, None)},
        )
        try:
            import jsonschema
        except ImportError:
            self.skipTest(
                "jsonschema is not installed; the schema half of this test needs it"
            )
        _code, live, _summary, _loopback = self.batch(
            answering(plan_answers()), self.LINES
        )
        wheel = Path(sc_decidr().module.__file__).parent / "templates"
        for schema, values in (
            (
                SKILL / "assets" / "schemas" / "jev-batch-request.schema.json",
                self.LINES,
            ),
            (wheel / "jev-batch-result.schema.json", [*lines, *live]),
        ):
            validator = jsonschema.Draft202012Validator(
                json.loads(schema.read_text(encoding="utf-8"))
            )
            for value in values:
                validator.validate(value)

    def test_stdin_matches_file_input(self):
        from_file = self.subprocess_batch(
            "--input", self.put("in.jsonl", jsonl(self.LINES))
        )
        from_stdin = self.subprocess_batch(stdin=jsonl(self.LINES).encode("utf-8"))
        self.assertEqual((from_file.returncode, from_stdin.returncode), (0, 0))
        self.assertEqual(len(from_file.stdout.splitlines()), 6)
        self.assertEqual(from_stdin.stdout, from_file.stdout)

    def test_every_live_line_is_a_row_with_its_session(self):
        """REQ-JEV-0002: three request lines produce three result lines and three rows, on one Run."""
        three = [
            request_line(f"s{n}", f"Item {n}.", ("cur", PLAN_QS["questions"]))
            for n in (1, 2, 3)
        ]
        code, lines, summary, _live = self.batch(
            answering(plan_answers(rel_p=0.7)), three
        )
        self.assertEqual((code, summary, len(lines)), (0, None, 3))
        by_id = {x["request_id"]: x for x in lines}
        self.assertEqual(
            self.rows,
            [
                [
                    n - 1,
                    f"s{n}",
                    "ANC-001",
                    "cur",
                    1,
                    "satisfied",
                    0.7,
                    "satisfied",
                    0.6,
                    1,
                    None,
                    by_id[f"batch/s{n}/ANC-001/cur/r1"]["session_id"],
                    "cur",
                ]
                for n in (1, 2, 3)
            ],
        )
        self.assertEqual(len({x["session_id"] for x in lines}), 3)
        self.assertEqual(len({x["run_id"] for x in lines}), 1)
        self.assertEqual(self.ended, [["complete", '{"lines": 3, "failed": 0}']])

    def test_repeats_are_asked_of_jev_and_a_single_run_may_use_the_cache(self):
        with Loopback(answering(plan_answers())) as live:
            source = self.put("in.jsonl", jsonl(self.LINES[1:]))
            for extra, sent in (([], 1), ([], 1), (["--repeat", "3"], 4)):
                with self.subTest(extra=extra, sent=sent):
                    code, out = run_cli(["batch", "--input", source, *extra])
                    self.assertEqual((code, len(live.bodies)), (0, sent), out)

    def test_dry_run_and_fixture_run_write_nothing(self):
        source = self.put("in.jsonl", jsonl(self.LINES[1:]))
        for extra in (["--dry-run"], []):
            with self.subTest(extra=extra):
                proc = self.subprocess_batch("--input", source, *extra)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(len(self.parsed(proc.stdout)), 2)
                self.assertFalse(self.home.exists())
        for line in self.parsed(
            self.subprocess_batch("--input", source, "--dry-run").stdout
        ):
            self.assertEqual(
                (line["ok"], line["verdict"], line["error"], line["session_id"]),
                (False, None, None, None),
            )

    def test_a_dry_run_line_shows_the_exact_request_redacted(self):
        text = "Send Authorization: Bearer abc.def with each call."
        lines = [
            request_line("s1", text, ("cur", PLAN_QS["questions"]), ("alt", alt_set(1)))
        ]
        source = self.put("in.jsonl", jsonl(lines))
        proc = self.subprocess_batch("--input", source, "--dry-run")
        self.assertEqual((proc.returncode, proc.stderr), (0, b""))
        shown = {x["request_id"]: x["request"] for x in self.parsed(proc.stdout)}

        def composed(questions, item_text):
            anchor = {k: ANCHOR_STATE[k] for k in ("id", "statement", "scope")}
            return {
                "model": jj.DEFAULT_MODEL,
                "state": {
                    "anchor": anchor,
                    "item": {"id": "s1", "title": "", "text": item_text},
                },
                "questions": questions,
            }

        redacted = "Send Authorization: Bearer <redacted> with each call."
        sets = {"cur": PLAN_QS["questions"], "alt": alt_set(1)}
        self.assertEqual(
            shown,
            {
                f"run-7/s1/ANC-001/{name}/r{n}": composed(questions, redacted)
                for name, questions in sets.items()
                for n in (1, 2)
            },
        )
        _code, _lines, _summary, live = self.batch(
            answering(plan_answers()), [request_line("s1", text, ("cur", sets["cur"]))]
        )
        (sent,) = live.bodies
        self.assertEqual(
            (sent["state"], sent["questions"]),
            (composed({}, text)["state"], sets["cur"]),
        )

    def test_stdout_lines_end_in_lf_where_text_stdout_writes_crlf(self):
        """On Windows a text-mode stdout turns "\n" into "\r\n"; the result lines must still end in LF.
        The child gets the same CRLF-translating stdout on every OS, so this check does not depend on the runner OS."""
        wrapper = (
            "import runpy, sys; sys.stdout.reconfigure(newline='\\r\\n'); sys.argv = sys.argv[1:]; "
            "runpy.run_path(sys.argv[0], run_name='__main__')"
        )
        argv = [
            sys.executable,
            "-c",
            wrapper,
            str(SCRIPTS / "jev_judge.py"),
            "batch",
            "--answers-file",
            self.put("answers.json", self.FIXTURE),
            "--input",
            self.put("in.jsonl", jsonl(self.LINES)),
        ]
        proc = run_child(argv, cwd=str(self.d))
        self.assertEqual((proc.returncode, proc.stderr), (0, b""))
        self.assertEqual(len(proc.stdout.splitlines()), 3)
        self.assertNotIn(b"\r", proc.stdout)

    def test_rows_and_returned_outcomes_keep_request_order_when_answers_finish_in_another(
        self,
    ):
        """The first request is answered only after the last one's result line is out."""
        completed = []

        def send(run, requests, *, on_result, **_options):
            records = []
            for position, request in enumerate(requests):
                checked = jj.decidr_client.check_answers(
                    request["questions"], plan_answers()
                )
                self.assertTrue(checked["ok"], checked)
                records.append(
                    {
                        "ok": True,
                        "position": position,
                        "value": checked["value"],
                        "run_id": run.run_id["value"],
                        "session_id": f"session-{position}",
                        "model_answered": "controlled",
                        "attempts": 1,
                    }
                )
            for position in (1, 0):
                on_result(records[position])
                completed.append(position)
            return {"ok": True, "value": records}

        two = [
            request_line(f"s{n}", "text", ("cur", PLAN_QS["questions"])) for n in (1, 2)
        ]
        with mock.patch.object(jj.decidr_client, "call_batch_results", send):
            code, lines, _summary, live = self.batch(
                answering(plan_answers()), two, "--max-workers", "2"
            )
        self.assertEqual((completed, live.bodies), ([1, 0], []))
        self.assertEqual(code, 0)
        self.assertEqual([x["request_id"].split("/")[1] for x in lines], ["s2", "s1"])
        self.assertEqual([row[:2] for row in self.rows], [[0, "s1"], [1, "s2"]])
        self.assertEqual(self.rows[0][11], lines[1]["session_id"])

    def test_failed_call_is_a_line_and_exit_2_with_the_error_on_stderr(self):
        self.FIXTURE = {
            "s1/cur": [
                {"__error__": "DECIDR.OVERLOADED"},
                {"__error__": "DECIDR.OVERLOADED"},
            ],
            "*": plan_answers(),
        }
        proc = self.subprocess_batch(
            "--repeat", "1", stdin=jsonl(self.LINES[:1]).encode("utf-8")
        )
        self.assertEqual(proc.returncode, 2)
        failed, answered = self.parsed(proc.stdout)
        self.assertEqual(
            (failed["request_id"], failed["ok"], failed["verdict"]),
            ("run-7/s1/ANC-001/cur/r1", False, None),
        )
        self.assertEqual(
            (failed["error"]["code"], failed["error"]["attempts"]),
            ("DECIDR.OVERLOADED", 2),
        )
        self.assertTrue(answered["ok"])
        self.assertEqual(json.loads(proc.stderr)["error"]["code"], "DECIDR.OVERLOADED")

    def test_a_failed_live_call_is_stored_before_the_next_result(self):
        stored = []
        write_line = jj.decidr_client.write_stdout_line

        def written(text):
            write_line(text)
            stored.append(Loopback.active.rows("SELECT count(*) FROM results")[0][0])

        def reply(body):
            first = "(1)" not in json.dumps(body)
            return (400, {"error": "controlled"}) if first else plan_answers()

        with mock.patch.object(jj.decidr_client, "write_stdout_line", written):
            code, lines, summary, _live = self.batch(
                reply, self.LINES[:1], "--max-workers", "1"
            )
        self.assertEqual((code, stored), (2, [1, 2]))
        self.assertEqual([x["ok"] for x in lines], [False, True])
        self.assertEqual(lines[0]["error"]["code"], "DECIDR.ERROR")
        self.assertEqual(summary["error"]["message"], lines[0]["error"]["message"])
        self.assertEqual(json.loads(self.rows[0][10]), lines[0]["error"])
        self.assertEqual((self.rows[0][5], self.rows[0][11]), (None, None))
        self.assertEqual(self.ended, [["complete", '{"lines": 2, "failed": 1}']])

    def test_a_canceled_batch_is_reported_as_canceled_with_no_verdict(self):
        """A controlled interrupt after one live answer but before its batch result is recorded."""

        def send_one_then_interrupt(run, requests, **_options):
            result = jj.decidr_client.call_result(run, requests[0])
            self.assertTrue(result["ok"], result)
            raise KeyboardInterrupt

        source = self.put("in.jsonl", jsonl(self.LINES))
        with (
            Loopback(answering(plan_answers())) as live,
            mock.patch.object(
                jj.decidr_client,
                "call_batch_results",
                side_effect=send_one_then_interrupt,
            ),
        ):
            code, envelope = run_cli(["batch", "--input", source, "--max-workers", "1"])
            rows = live.rows(ROWS)
            ended = live.rows("SELECT status FROM result_runs")
        self.assertEqual((code, ended, len(live.bodies)), (130, [["canceled"]], 1))
        self.assertEqual(envelope["error"]["code"], "CANCELED")
        self.assertEqual(rows, [])

    def test_bad_input_is_refused_before_any_line(self):
        def refused(lines_text, *extra):
            code, out = run_cli(
                [
                    "batch",
                    "--input",
                    self.put("bad.jsonl", lines_text),
                    "--dry-run",
                    *extra,
                ]
            )
            self.assertEqual((code, out["success"]), (2, False), out)
            return out["error"]["code"]

        good = jsonl(self.LINES)
        self.assertEqual(refused(good + "{not json\n"), "INPUT.MALFORMED")
        code, malformed = run_cli(
            [
                "batch",
                "--input",
                self.put("bad-jsonl.jsonl", good + "{not json\n"),
                "--dry-run",
            ]
        )
        self.assertEqual((code, malformed["error"]["code"]), (2, "INPUT.MALFORMED"))
        self.assertEqual(
            malformed["error"]["message"],
            "request line 3 is not JSON: Expecting property name enclosed in double quotes: line 1 column 2 (char 1)",
        )
        self.assertEqual(
            malformed["error"]["suggested_action"], "Write one JSON object per line."
        )
        self.assertEqual(
            refused(
                jsonl(
                    [
                        request_line(
                            "s1",
                            "x",
                            ("c", PLAN_QS["questions"]),
                            ("c", PLAN_QS["questions"]),
                        )
                    ]
                )
            ),
            "VALIDATION.INPUT",
        )
        self.assertEqual(
            refused(good + jsonl(self.LINES[:1])), "VALIDATION.INPUT"
        )  # the same request twice
        self.assertEqual(
            refused(jsonl([request_line("bad id", "x", ("c", PLAN_QS["questions"]))])),
            "VALIDATION.INPUT",
        )
        self.assertEqual(refused(good, "--max-workers", "5"), "VALIDATION.INPUT")
        self.assertEqual(refused("\n"), "INPUT.EMPTY")
        self.assertFalse(self.home.exists())

    def test_live_auth_failure_is_reported_from_the_typed_wheel_error(self):
        code, lines, summary, _live = self.batch(
            lambda _body: (401, {"error": "no"}), self.LINES[1:]
        )
        (line,) = lines
        self.assertEqual(
            (code, line["error"]["code"], summary["error"]["code"]),
            (2, "AUTH.CREDENTIALS", "AUTH.CREDENTIALS"),
        )
        self.assertIsNone(summary["data"])

    def test_batch_summary_keeps_auth_cause_after_other_requests_are_canceled(self):
        """Deliver the auth refusal, in-flight cancel and queued cancel by hand."""
        dispatched = []

        def send(run, requests, *, on_result, abort_on):
            self.assertEqual(abort_on, frozenset({"auth"}))
            self.assertEqual(len(requests), 3)
            dispatched.extend(requests[:2])
            records = []
            for position in range(3):
                category = "auth" if position == 1 else "cancelled"
                error = jj.ClientError(
                    "AUTH.CREDENTIALS" if position == 1 else "CANCELED",
                    "refused key" if position == 1 else "canceled",
                    action="Supply a key." if position == 1 else "Rerun.",
                    data={"category": category},
                )
                records.append(
                    {
                        "ok": False,
                        "position": position,
                        "error": error,
                        "run_id": run.run_id["value"],
                        "attempts": 1 if position < 2 else 0,
                    }
                )
            run.cancel()
            for position in (1, 0, 2):
                on_result(records[position])
            return {"ok": True, "value": records}

        three = [
            request_line(f"s{n}", "text", ("cur", PLAN_QS["questions"]))
            for n in (1, 2, 3)
        ]
        with mock.patch.object(jj.decidr_client, "call_batch_results", send):
            code, lines, summary, live = self.batch(
                answering(plan_answers()), three, "--max-workers", "2"
            )
        self.assertEqual(live.bodies, [])
        by_item = {x["request_id"].split("/")[1]: x for x in lines}
        self.assertEqual((code, len(dispatched), summary["unanswered"]), (2, 2, 3))
        self.assertEqual(
            {item: x["error"]["code"] for item, x in by_item.items()},
            {"s1": "CANCELED", "s2": "AUTH.CREDENTIALS", "s3": "CANCELED"},
        )
        self.assertEqual(summary["request_id"], by_item["s2"]["request_id"])
        self.assertEqual(
            (summary["error"]["message"], summary["error"]["suggested_action"]),
            (by_item["s2"]["error"]["message"], by_item["s2"]["error"]["action"]),
        )

    def test_the_wheel_retries_and_its_attempt_count_is_stored(self):
        busy = iter([(503, {"error": "busy"}), plan_answers()])
        code, lines, summary, live = self.batch(
            lambda _body: next(busy), self.LINES[1:]
        )
        self.assertEqual((code, summary, len(live.bodies)), (0, None, 2))
        self.assertTrue(lines[0]["ok"])
        self.assertEqual(self.rows[0][9], 2)
        code, lines, summary, live = self.batch(
            lambda _body: (503, {"error": "busy"}), self.LINES[1:]
        )
        self.assertEqual(
            (code, summary["error"]["code"], lines[0]["error"]["attempts"]),
            (2, "DECIDR.OVERLOADED", len(live.bodies)),
        )
        self.assertEqual(self.rows[0][9], len(live.bodies))


if __name__ == "__main__":
    unittest.main()
