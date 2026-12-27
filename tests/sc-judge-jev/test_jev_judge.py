"""Unit tests for scripts/jev_judge.py's Jev layer. Standard library only; no network is ever touched.

Ported from plan-anchor's tests/sc-plan-anchor/test_jev_judge.py: the credential lookup, the gating
table (decide), response validation, HTTP error mapping, redaction and CLI error handling. A test that
sends uses a `Loopback` provider on 127.0.0.1.
"""

import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from child_support import run_child
from jev_support import (
    SCRIPTS,
    SKILL,
    Loopback,
    answering,
    isolated_test_environment,
)  # noqa: F401 - renders the scripts and puts them on sys.path
import jev_judge as jj  # noqa: E402

PLAN_ROLES = {
    "relevance": "relevant",
    "compliance": "addressed",
    "conflict": "contradicted",
}
DEV_ROLES = {
    "relevance": "relevant",
    "compliance": "implemented",
    "conflict": "violated",
    "evidence": "evidenced",
}
OPTIONS = ("yes", "no", "unclear")
STATEMENT = "The runtime crates are created by copying the legacy repo's runtime crates and deleting the legacy-specific modules; no runtime crate is written from scratch."


def answer(choice, p=0.9, options=OPTIONS):
    rest = round((1 - p) / (len(options) - 1), 4)
    probs = {o: (p if o == choice else rest) for o in options}
    return {"type": "choice", "choice": choice, "confidence": p, "probabilities": probs}


def plan_answers(
    rel="yes", comp="yes", conf="no", p=0.9, rel_p=None, comp_p=None, conf_p=None
):
    return {
        "relevant": answer(rel, rel_p if rel_p is not None else p),
        "addressed": answer(comp, comp_p if comp_p is not None else p),
        "contradicted": answer(conf, conf_p if conf_p is not None else p),
    }


def typed_answers(answers):
    """The wheel's typed form of wire answers, without its checks (a table test may name an impossible choice)."""
    kinds = {
        "choice": jj.decidr_client.ChoiceAnswer,
        "noul": jj.decidr_client.NoulAnswer,
    }
    return {
        qid: kinds[wire["type"]](**{k: v for k, v in wire.items() if k != "type"})
        for qid, wire in answers.items()
    }


def dev_answers(rel="yes", comp="yes", conf="no", evid="yes", p=0.9, evid_p=None):
    return {
        "relevant": answer(rel, p),
        "implemented": answer(comp, p),
        "violated": answer(conf, p),
        "evidenced": answer(evid, evid_p if evid_p is not None else p),
    }


def write(d, name, value):
    path = Path(d) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value) if not isinstance(value, str) else value, encoding="utf-8"
    )
    return str(path)


_LIVE = {
    operation: getattr(jj.decidr_client, operation)
    for operation in ("call_result", "call_batch_results")
}


def run_cli(argv):
    """Run main() in-process; returns (exit code, parsed JSON or raw text)."""
    buf = io.StringIO()
    with contextlib.ExitStack() as controlled:
        controlled.enter_context(
            mock.patch.object(jj.decidr_client, "_logger_handle", None)
        )
        if Loopback.active is None:
            for operation in ("call_result", "call_batch_results"):
                if getattr(jj.decidr_client, operation) is _LIVE[operation]:
                    controlled.enter_context(
                        mock.patch.object(
                            jj.decidr_client,
                            operation,
                            side_effect=AssertionError(
                                "unit test reached an uncontrolled native decision call"
                            ),
                        )
                    )
        controlled.enter_context(contextlib.redirect_stdout(buf))
        code = jj.main(argv)
    out = buf.getvalue()
    try:
        return code, json.loads(out)
    except json.JSONDecodeError:
        return code, out


@contextlib.contextmanager
def env(**values):
    # Unit fixtures control the environment; sc-agent owns credential resolution.
    with mock.patch.dict(os.environ, isolated_test_environment(values), clear=True):
        yield


def ok(result):
    """The value of an Ok result; any Err fails the test with the error it carries."""
    if not isinstance(result, jj.Ok):
        raise AssertionError(f"expected Ok, got {result!r}")
    return result.value


def failure(result):
    """The ClientError of an Err result; an Ok fails the test."""
    if not isinstance(result, jj.Err) or not isinstance(result.error, jj.ClientError):
        raise AssertionError(f"expected Err(ClientError), got {result!r}")
    return result.error


def request_line(
    item_id="ex-42",
    text="Sprint 2 copies the legacy runtime crates.",
    candidate="cur",
    questions=None,
):
    """One batch request line with the shipped plan question set as its only candidate."""
    if questions is None:
        questions = ok(jj.load_question_set("plan")).questions
    return {
        "item": {"id": item_id, "title": "", "text": text},
        "anchor": {
            "id": "ANC-001",
            "statement": STATEMENT,
            "scope": "the runtime crates",
            "kind": "directive",
        },
        "questions": [{"candidate_id": candidate, "questions": questions}],
    }


def jsonl(lines):
    return "".join(json.dumps(x) + "\n" for x in lines)


def result_lines(text):
    return [json.loads(x) for x in text.splitlines() if x.strip()]


class ConsentBoundaryTests(unittest.TestCase):
    def test_remote_preflight_uses_the_shared_consent_gate(self):
        with mock.patch.object(
            jj.decidr_client,
            "remote_judge_consent",
            return_value={"ok": True, "value": None},
        ) as consent:
            self.assertEqual(
                jj.decidr_client.remote_preflight(
                    "controlled-repository", "record text"
                ),
                {"ok": True, "value": None},
            )
        consent.assert_called_once_with("controlled-repository", "record text")
        self.assertFalse(hasattr(jj, "remote_judge_consent"))

    def test_remote_preflight_propagates_the_shared_refusal(self):
        refused = jj.ClientError("POLICY.REMOTE_JUDGE_DISABLED", "consent is absent")
        with mock.patch.object(
            jj.decidr_client,
            "remote_judge_consent",
            return_value={"ok": False, "error": refused},
        ):
            got = jj.decidr_client.remote_preflight(
                "controlled-repository", "record text"
            )
        self.assertIs(got["error"], refused)


class DecideTests(unittest.TestCase):
    def decide(self, answers, roles=PLAN_ROLES, t=0.6):
        return jj.decide(typed_answers(answers), roles, t)

    def test_row1_not_applicable(self):
        self.assertEqual(
            self.decide(plan_answers(rel="no", comp="no", conf="no"))[0],
            "not_applicable",
        )
        # relevance "no" below threshold falls through to underspecified
        self.assertEqual(
            self.decide(plan_answers(rel="no", rel_p=0.5))[0], "underspecified"
        )

    def test_row2_contradicted_outranks_underspecification(self):
        self.assertEqual(
            self.decide(plan_answers(rel="yes", comp="no", conf="yes"))[0],
            "contradicted",
        )
        self.assertEqual(
            self.decide(plan_answers(rel="unclear", comp="unclear", conf="yes"))[0],
            "contradicted",
        )
        self.assertEqual(
            self.decide(plan_answers(rel="yes", comp="no", conf="yes", conf_p=0.55))[0],
            "not_addressed",
        )

    def test_row3_underspecified(self):
        self.assertEqual(self.decide(plan_answers(rel="unclear"))[0], "underspecified")
        self.assertEqual(self.decide(plan_answers(rel_p=0.59))[0], "underspecified")
        self.assertEqual(self.decide(plan_answers(comp="unclear"))[0], "underspecified")
        # a low-confidence conflict yes (or unclear) never passes, even when compliance is a confident yes
        self.assertEqual(
            self.decide(plan_answers(conf="yes", conf_p=0.4)), ("underspecified", 0.4)
        )
        self.assertEqual(self.decide(plan_answers(conf="unclear"))[0], "underspecified")
        self.assertEqual(
            self.decide(plan_answers(conf="no", conf_p=0.25))[0], "underspecified"
        )
        verdict, min_conf = self.decide(plan_answers(comp_p=0.3))
        self.assertEqual((verdict, min_conf), ("underspecified", 0.3))

    def test_row4_not_addressed(self):
        self.assertEqual(self.decide(plan_answers(comp="no"))[0], "not_addressed")

    def test_row5_asserted_only_needs_evidence_role(self):
        self.assertEqual(
            self.decide(dev_answers(evid="no"), DEV_ROLES)[0], "asserted_only"
        )
        self.assertEqual(
            self.decide(dev_answers(evid="no", evid_p=0.4), DEV_ROLES)[0], "satisfied"
        )
        self.assertEqual(
            self.decide(dev_answers(evid="unclear"), DEV_ROLES)[0], "satisfied"
        )
        no_evidence_role = {k: v for k, v in DEV_ROLES.items() if k != "evidence"}
        self.assertEqual(
            self.decide(dev_answers(evid="no"), no_evidence_role)[0], "satisfied"
        )

    def test_row6_satisfied_and_min_confidence(self):
        verdict, min_conf = self.decide(
            plan_answers(rel_p=0.95, comp_p=0.7, conf_p=0.8)
        )
        self.assertEqual((verdict, min_conf), ("satisfied", 0.7))

    def test_row7_fallthrough(self):
        answers = plan_answers()
        answers["addressed"]["choice"] = "maybe"
        self.assertEqual(self.decide(answers)[0], "underspecified")
        self.assertEqual(self.decide({}), ("underspecified", 0.0))

    def test_threshold_boundaries(self):
        self.assertEqual(self.decide(plan_answers(p=0.6), t=0.6)[0], "satisfied")
        self.assertEqual(self.decide(plan_answers(p=0.6), t=0.61)[0], "underspecified")
        self.assertEqual(
            self.decide(plan_answers(rel="no", p=0.1), t=0.0)[0], "not_applicable"
        )

    def test_typed_noul_answers(self):
        self.assertEqual(
            jj.answer_choice(jj.decidr_client.NoulAnswer(0.8)),
            ("yes", 0.6000000000000001),
        )
        self.assertEqual(
            jj.answer_choice(jj.decidr_client.NoulAnswer(0.2)), ("no", 0.6)
        )
        self.assertEqual(
            jj.answer_choice(jj.decidr_client.NoulAnswer(0.5)), ("yes", 0.0)
        )
        answers = plan_answers()
        answers["contradicted"] = {"type": "noul", "noul": 0.9}
        self.assertEqual(self.decide(answers)[0], "contradicted")

    def test_raw_answer_dicts_are_not_a_second_consumer_surface(self):
        for value in (
            {"type": "noul", "noul": 0.8},
            {"probability": 0.2},
            {"p": 0.5},
            answer("yes"),
        ):
            with self.subTest(answer=value), self.assertRaises(AttributeError):
                jj.answer_choice(value)


class RedactionTests(unittest.TestCase):
    def test_every_emitted_value_redacts_the_live_key_and_bearer_tokens(self):
        buf = io.StringIO()
        with env(TYPESAFE_API_KEY="ts-secret-123456"), contextlib.redirect_stdout(buf):
            jj.emit(
                {"message": "key=ts-secret-123456", "header": "Bearer another-secret"}
            )
        rendered = buf.getvalue()
        self.assertNotIn("ts-secret-123456", rendered)
        self.assertNotIn("another-secret", rendered)
        self.assertEqual(
            json.loads(rendered),
            {"message": "key=<redacted>", "header": "Bearer <redacted>"},
        )

    def test_batch_result_lines_and_rows_never_carry_the_key(self):
        key = "ts-secret-123456"
        with (
            tempfile.TemporaryDirectory() as d,
            Loopback(lambda body: (400, {"error": f"token {key} refused"})) as live,
            mock.patch.dict(os.environ, {"TYPESAFE_API_KEY": key}),
            contextlib.redirect_stderr(io.StringIO()) as stderr,
        ):
            src = write(d, "in.jsonl", jsonl([request_line(item_id=key)]))
            code, out = run_cli(["batch", "--input", src])
            ((stored, error),) = live.rows(
                "SELECT detail_json, error_json FROM judge_jev_results"
            )
        self.assertEqual((code, out["ok"]), (2, False), out)
        self.assertIn("<redacted>", out["request_id"])
        for text in (json.dumps(out), stderr.getvalue(), stored, error):
            self.assertNotIn(key, text)


class ErrorHandlingTests(unittest.TestCase):
    def test_load_json_rejects_non_files(self):
        with tempfile.TemporaryDirectory() as d:
            for bad in ("", d, str(Path(d) / "missing.json")):
                self.assertEqual(
                    failure(jj.load_json(bad, "thing")).code, "INPUT.MISSING", bad
                )
            bad_json = write(d, "bad.json", "{")
            self.assertEqual(
                failure(jj.load_json(bad_json, "thing")).code, "INPUT.MALFORMED"
            )
            good = write(d, "good.json", {"a": 1})
            self.assertEqual(ok(jj.load_json(good, "thing")), {"a": 1})

    def test_every_file_argument_yields_json_errors(self):
        with tempfile.TemporaryDirectory() as d:
            missing = str(Path(d) / "none.jsonl")
            code, out = run_cli(["batch", "--input", missing, "--dry-run"])
            self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MISSING"))
            src = write(d, "in.jsonl", jsonl([request_line()]))
            code, out = run_cli(["batch", "--input", src, "--answers-file", missing])
            self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MISSING"))
            self.assertFalse((Path(d) / "runs").exists())

    def test_missing_sc_decidr_is_a_typed_dependency_error(self):
        """Every script that needs the wheel says so, as a separate process that cannot import it; --help works."""
        without = (
            "import runpy, sys; sys.modules['sc_agent'] = None; sys.path[0] = sys.argv.pop(1); "
            "runpy.run_path(sys.argv.pop(1), run_name='__main__')"
        )
        for script, *argv in (
            ["jev_judge.py", "quality", "--adr", "A", "--index", "x", "--dry-run"],
            ["jev_gate.py", "run-1"],
            ["crosscheck_report.py", "run-1", "--index", "x"],
        ):
            with self.subTest(script=script):
                child = [sys.executable, "-c", without, str(SCRIPTS)]
                child.append(str(SCRIPTS / script))
                for help_argv in (["--help"], [*argv[:1], "--help"]):
                    done = run_child([*child, *help_argv])
                    self.assertEqual((done.returncode, done.stderr), (0, b""))
                    self.assertIn(b"usage: ", done.stdout)
                done = run_child([*child, *argv])
                out = json.loads(done.stdout)
                self.assertEqual(
                    (done.returncode, done.stderr, out["error"]["code"]),
                    (2, b"", "DEPENDENCY.SC_DECIDR"),
                )
                self.assertIn(
                    "pip install 'sc-decidr==", out["error"]["suggested_action"]
                )

    def test_unexpected_exceptions_become_script_internal(self):
        with mock.patch.object(jj, "cmd_batch", side_effect=RuntimeError("boom")):
            code, out = run_cli(["batch", "--input", "x"])
        self.assertEqual(
            (code, out["error"]["code"], out["error"]["message"]),
            (2, "SCRIPT.INTERNAL", "RuntimeError: boom"),
        )
        self.assertEqual(
            out["error"]["suggested_action"],
            "Report this with the command line; check the JSON inputs against references/jev-api.md.",
        )
        with mock.patch.object(jj, "cmd_batch", side_effect=KeyboardInterrupt):
            code, out = run_cli(["batch", "--input", "x"])
        self.assertEqual((code, out["canceled"]), (130, True))

    def test_numeric_flags_are_checked(self):
        for flag, value in (
            ("--threshold", "high"),
            ("--max-workers", "2.5"),
            ("--repeat", "lots"),
            ("--timeout", "soon"),
        ):
            with env():
                code, out = run_cli(["batch", "--input", "x", "--dry-run", flag, value])
            self.assertEqual(
                (code, out["error"]["code"]), (2, "VALIDATION.INPUT"), flag
            )
            self.assertIn(f"argument {flag}: invalid", out["error"]["message"])
        self.assertEqual(
            (jj.DEFAULT_MODEL, jj.DEFAULT_THRESHOLD),
            ("jev-latest", 0.6),
        )
        self.assertEqual(jj.BATCH_MAX_WORKERS, 4)

    def test_out_of_range_values_are_validation_input(self):
        with tempfile.TemporaryDirectory() as d:
            src = write(d, "in.jsonl", jsonl([request_line()]))
            for flag, value in (
                ("--threshold", "1.5"),
                ("--max-workers", "0"),
                ("--repeat", "0"),
                ("--request-prefix", "a b"),
            ):
                code, out = run_cli(["batch", "--input", src, "--dry-run", flag, value])
                self.assertEqual(
                    (code, out["error"]["code"]), (2, "VALIDATION.INPUT"), flag
                )
            self.assertFalse((Path(d) / "runs").exists())

    def test_a_request_of_any_size_is_sent(self):
        """The provider owns the size limit: judge-jev sends the whole request and never truncates it."""
        text = "x" * 100_000
        with (
            tempfile.TemporaryDirectory() as d,
            Loopback(answering(plan_answers())) as live,
        ):
            src = write(d, "in.jsonl", jsonl([request_line(text=text)]))
            code, out = run_cli(["batch", "--input", src])
        self.assertEqual((code, out["ok"]), (0, True), out)
        self.assertEqual(live.bodies[0]["state"]["item"]["text"], text)

    def test_exit_codes(self):
        # A command that ran exits 0; only a failure to run is nonzero, and never 1.
        self.assertFalse(hasattr(jj, "exit_code_for"))
        with tempfile.TemporaryDirectory() as d:
            src = write(d, "in.jsonl", jsonl([request_line()]))
            code, out = run_cli(["batch", "--input", src, "--dry-run"])
            self.assertEqual(
                (code, out["ok"], out["error"], out["run_id"]), (0, False, None, None)
            )
            code, out = run_cli(["batch", "--input", str(Path(d) / "missing.jsonl")])
            self.assertEqual((code, out["success"], out["data"]), (2, False, None))
            self.assertEqual(
                set(out["error"]),
                {"code", "message", "recoverable", "suggested_action"},
            )

    def test_documented_question_sets_load(self):
        for gate in ("plan", "dev"):
            qs = ok(jj.load_question_set(gate))
            self.assertEqual(qs.gate, gate)
            for q in qs.questions.values():
                self.assertEqual(set(q["criteria"]), set(OPTIONS))
        self.assertEqual(
            set(ok(jj.load_question_set("dev")).roles),
            {"relevance", "compliance", "conflict", "evidence"},
        )
        self.assertEqual(
            failure(jj.load_question_set("plan", str(Path(__file__)))).code,
            "INPUT.MALFORMED",
        )

    def test_batch_and_quality_are_the_subcommands(self):
        parser = jj.build_parser()
        sub = next(a for a in parser._actions if a.dest == "cmd")
        self.assertEqual(
            sorted(sub.choices),
            [
                "batch",
                "compare-definition",
                "crosscheck",
                "doctor",
                "drift",
                "implements",
                "quality",
                "validate",
            ],
        )


if __name__ == "__main__":
    unittest.main()
