"""jev_gate.py: the median confidence gate over repeated quality runs, offline. The gate's own cases give it the results
``jev_store`` would read; ``test_routing_not_gated`` runs the installed script on stored runs."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from unittest import mock

from jev_support import Loopback, answering, served
import jev_gate  # noqa: E402
from result import Ok, run_main  # noqa: E402
from test_jev_judge import (  # noqa: E402
    jsonl,
    plan_answers,
    request_line,
    run_cli,
    write,
)
from test_quality import INDEX, tree_answers  # noqa: E402


def req(record_id, verdict, statements):
    """A quality result for a REQ: ``statements`` is ``[(index, text, {question: (choice, confidence)})]``."""
    reason = [
        {
            "statement": {"index": index, "modal": "Must", "text": text},
            "answers": [
                {"id": q, "choice": c, "confidence": conf}
                for q, (c, conf) in answers.items()
            ],
        }
        for index, text, answers in statements
    ]
    return {
        "record": {"id": record_id, "kind": "req"},
        "verdict": verdict,
        "waves": [
            {"node": "wave-1", "per": "statement", "reason": reason, "verdict": verdict}
        ],
    }


def adr(record_id, verdict, answers):
    return {
        "record": {"id": record_id, "kind": "adr"},
        "verdict": verdict,
        "waves": [
            {
                "node": "wave-1",
                "verdict": verdict,
                "reason": [
                    {"id": q, "choice": c, "confidence": conf}
                    for q, (c, conf) in answers.items()
                ],
            }
        ],
    }


class GateCase(unittest.TestCase):
    def setUp(self):
        self.stored = {}

    def write(self, run_id, results):
        """Make ``results`` what the tables hold for ``run_id``."""
        self.stored[run_id] = Ok(
            ({r["record"]["id"]: r for r in results}, {f"session of {run_id}"})
        )
        return run_id

    def run_gate(self, *argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(jev_gate.jev_store, "quality_results", self.stored.get),
            mock.patch.object(sys, "argv", ["jev_gate.py", *argv]),
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(stderr),
        ):
            code = run_main(jev_gate.main)
        return code, json.loads(stdout.getvalue()), stderr.getvalue()

    def gate(self, *argv):
        code, out, err = self.run_gate(*argv)
        self.assertEqual(
            (code, out["success"], out["error"], err), (0, True, None, ""), out
        )
        return out["data"]

    def three(
        self,
        record_id,
        confidences,
        verdicts=("yes", "yes", "yes"),
        text="X MUST do A.",
    ):
        return [
            self.write(
                f"r{i}.json",
                [
                    req(
                        record_id,
                        verdict,
                        [
                            (
                                1,
                                text,
                                {"term": ("none", conf), "check": ("unit test", 0.9)},
                            )
                        ],
                    )
                ],
            )
            for i, (conf, verdict) in enumerate(zip(confidences, verdicts))
        ]


class MedianGateTests(GateCase):
    def test_a_dip_below_the_gate_in_one_run_still_passes_on_the_median(self):
        data = self.gate(*self.three("REQ-A-0001", (0.64, 0.52, 0.66)))
        record = data["records"][0]
        self.assertEqual((data["runs"], data["passed"], data["failed"]), (3, 1, 0))
        self.assertTrue(record["pass"])
        self.assertEqual(record["low"], [])
        self.assertEqual(
            (record["lowest"]["question"], record["lowest"]["median"]), ("term", 0.64)
        )

    def test_a_median_below_the_gate_fails_and_names_the_answer(self):
        data = self.gate(*self.three("REQ-A-0001", (0.61, 0.52, 0.48)))
        record = data["records"][0]
        self.assertFalse(record["pass"])
        (low,) = record["low"]
        self.assertEqual(
            (
                low["statement"],
                low["question"],
                low["choice"],
                low["median"],
                low["confidences"],
                low["runner_up"],
            ),
            (1, "term", "none", 0.52, [0.61, 0.52, 0.48], None),
        )

    def test_failing_and_weak_records_preserve_each_runs_reasons(self):
        files = []
        for i in range(3):
            records = []
            for rid, verdict, confidence in (
                ("REQ-A-0001", "no", 0.9),
                ("REQ-A-0002", "yes", 0.4),
            ):
                record = req(
                    rid, verdict, [(1, "X MUST do A.", {"term": ("bad", confidence)})]
                )
                answer = record["waves"][0]["reason"][0]["answers"][0]
                answer["criterion"] = f"Fix: reason {i}"
                if i != 1:
                    answer["runner_up"] = {
                        "choice": f"alternative-{i}",
                        "probability": 0.2 + i / 10,
                        "criterion": f"alternative reason {i}",
                    }
                records.append(record)
            files.append(self.write(f"reasons-{i}.json", records))
        records = {record["id"]: record for record in self.gate(*files)["records"]}
        for rid in ("REQ-A-0001", "REQ-A-0002"):
            record = records[rid]
            self.assertFalse(record["pass"])
            (entry,) = record["answers"]
            self.assertEqual(entry["criterion"], "Fix: reason 0")
            self.assertEqual(
                [run["criterion"] for run in entry["runs"]],
                [f"Fix: reason {i}" for i in range(3)],
            )
            self.assertEqual([run["choice"] for run in entry["runs"]], ["bad"] * 3)
            self.assertEqual(
                [run["confidence"] for run in entry["runs"]],
                [0.9 if rid == "REQ-A-0001" else 0.4] * 3,
            )
            self.assertIsNone(entry["runs"][1]["runner_up"])
            self.assertEqual(
                entry["runs"][2]["runner_up"],
                {
                    "choice": "alternative-2",
                    "probability": 0.4,
                    "criterion": "alternative reason 2",
                },
            )
            self.assertEqual(bool(record["low"]), rid == "REQ-A-0002")

    def test_the_aggregate_runner_up_copies_a_runs_criterion_or_is_null(self):
        for with_criterion in (True, False):
            files = []
            for i in range(3):
                record = req(
                    "REQ-A-0003", "yes", [(1, "X MUST do A.", {"term": ("bad", 0.4)})]
                )
                answer = record["waves"][0]["reason"][0]["answers"][0]
                answer["probabilities"] = {"bad": 0.4, "other": 0.35, "third": 0.25}
                answer["runner_up"] = {"choice": "other", "probability": 0.35}
                if with_criterion:
                    answer["runner_up"]["criterion"] = f"other reason {i}"
                files.append(self.write(f"agg-{with_criterion}-{i}.json", [record]))
            (entry,) = self.gate(*files)["records"][0]["answers"]
            self.assertEqual(
                (entry["runner_up"]["choice"], entry["runner_up"]["probability"]),
                ("other", 0.35),
            )
            if with_criterion:
                self.assertEqual(entry["runner_up"]["criterion"], "other reason 0")
            else:
                self.assertIsNone(entry["runner_up"]["criterion"])

    def test_the_threshold_passes_at_t_and_can_be_raised(self):
        runs = self.three("REQ-A-0001", (0.6, 0.6, 0.7))
        self.assertTrue(self.gate(*runs)["records"][0]["pass"])
        # median 0.6 against t = 0.7: below the borderline band [0.65, 0.75) (REQ-JEV-0226), so it fails
        self.assertFalse(self.gate("--threshold", "0.7", *runs)["records"][0]["pass"])

    def test_a_no_verdict_in_most_runs_fails_whatever_the_confidences(self):
        runs = self.three("REQ-A-0001", (0.9, 0.9, 0.9), verdicts=("no", "no", "yes"))
        record = self.gate(*runs)["records"][0]
        self.assertFalse(record["pass"])
        self.assertEqual(record["verdicts"], ["no", "no", "yes"])
        self.assertTrue(
            self.gate(
                *self.three(
                    "REQ-A-0001", (0.9, 0.9, 0.9), verdicts=("no", "yes", "yes")
                )
            )["records"][0]["pass"]
        )

    def test_diagnostic_answers_never_gate(self):
        runs = [
            self.write(
                f"r{i}.json",
                [
                    req(
                        "REQ-A-0001",
                        "yes",
                        [
                            (
                                1,
                                "X MUST do A.",
                                {
                                    "term": ("none", 0.8),
                                    "d_term_where": ("reference", 0.1),
                                },
                            )
                        ],
                    )
                ],
            )
            for i in range(3)
        ]
        record = self.gate(*runs)["records"][0]
        self.assertTrue(record["pass"])
        self.assertEqual(record["lowest"]["question"], "term")

    def test_an_adr_gates_on_its_record_level_answers(self):
        runs = [
            self.write(
                f"r{i}.json",
                [
                    adr(
                        "ADR-A-0001",
                        "yes",
                        {
                            "context": ("problem and forces", conf),
                            "alternatives": ("named with reasons rejected", 1.0),
                        },
                    )
                ],
            )
            for i, conf in enumerate((0.38, 0.41, 0.72))
        ]
        record = self.gate(*runs)["records"][0]
        self.assertFalse(record["pass"])
        self.assertEqual(
            (
                record["kind"],
                record["low"][0]["statement"],
                record["low"][0]["question"],
                record["low"][0]["median"],
            ),
            ("adr", None, "context", 0.41),
        )

    def test_one_run_gates_on_that_run(self):
        data = self.gate(self.three("REQ-A-0001", (0.54,), verdicts=("yes",))[0])
        self.assertEqual((data["runs"], data["records"][0]["pass"]), (1, False))


class RunnerUpTests(GateCase):
    def entry(self, conf, probabilities, runner):
        return {
            "id": "obligations",
            "choice": "1",
            "confidence": conf,
            "probabilities": probabilities,
            "runner_up": runner,
        }

    def run_file(self, name, conf, probabilities, runner):
        result = {
            "record": {"id": "REQ-A-0001", "kind": "req"},
            "verdict": "yes",
            "waves": [
                {
                    "node": "wave-1",
                    "reason": [
                        {
                            "statement": {"index": 2, "text": "X MUST do A and B."},
                            "answers": [self.entry(conf, probabilities, runner)],
                        }
                    ],
                }
            ],
        }
        return self.write(name, [result])

    def test_a_low_answer_names_the_option_jev_nearly_chose_with_its_median_probability_and_criterion(
        self,
    ):
        two = {
            "choice": "2",
            "probability": 0.3,
            "criterion": "Two independent obligations.",
        }
        runs = [
            self.run_file("a.json", 0.48, {"1": 0.61, "2": 0.30, "3": 0.09}, two),
            self.run_file(
                "b.json",
                0.41,
                {"1": 0.55, "2": 0.38, "3": 0.07},
                {**two, "probability": 0.38},
            ),
            self.run_file(
                "c.json",
                0.52,
                {"1": 0.64, "2": 0.26, "3": 0.10},
                {**two, "probability": 0.26},
            ),
        ]
        (low,) = self.gate(*runs)["records"][0]["low"]
        self.assertEqual(
            (low["median"], low["runner_up"]),
            (
                0.48,
                {
                    "choice": "2",
                    "probability": 0.3,
                    "criterion": "Two independent obligations.",
                },
            ),
        )

    def test_runs_without_probabilities_report_no_runner_up(self):
        (low,) = self.gate(*self.three("REQ-A-0001", (0.5, 0.5, 0.5)))["records"][0][
            "low"
        ]
        self.assertIsNone(low["runner_up"])

    def test_no_runner_up_when_no_other_option_has_any_probability(self):
        runs = [
            self.run_file(f"{i}.json", 0.5, {"1": 1.0, "2": 0.0}, None)
            for i in range(3)
        ]
        self.assertIsNone(self.gate(*runs)["records"][0]["low"][0]["runner_up"])


class ComparabilityTests(GateCase):
    def test_runs_of_different_text_are_not_comparable(self):
        a = self.write(
            "a.json",
            [req("REQ-A-0001", "yes", [(1, "X MUST do A.", {"term": ("none", 0.9)})])],
        )
        b = self.write(
            "b.json",
            [req("REQ-A-0001", "yes", [(1, "X MUST do B.", {"term": ("none", 0.9)})])],
        )
        c = self.write(
            "c.json",
            [req("REQ-A-0001", "yes", [(1, "X MUST do A.", {"term": ("none", 0.9)})])],
        )
        record = self.gate(a, b, c)["records"][0]
        self.assertEqual(
            (record["pass"], record["comparable"], record["low"]), (False, False, [])
        )

    def test_a_record_missing_from_a_run_is_not_comparable(self):
        both = [
            req("REQ-A-0001", "yes", [(1, "X MUST do A.", {"term": ("none", 0.9)})]),
            req("REQ-A-0002", "yes", [(1, "Y MUST do B.", {"term": ("none", 0.9)})]),
        ]
        data = self.gate(
            self.write("a.json", both),
            self.write("b.json", both[:1]),
            self.write("c.json", both),
        )
        by_id = {record["id"]: record for record in data["records"]}
        self.assertTrue(by_id["REQ-A-0001"]["pass"])
        self.assertEqual(
            (by_id["REQ-A-0002"]["pass"], by_id["REQ-A-0002"]["comparable"]),
            (False, False),
        )
        self.assertEqual((data["passed"], data["failed"]), (1, 1))


class ErrorTests(GateCase):
    def failed(self, code, *argv):
        rc, out, err = self.run_gate(*argv)
        self.assertEqual(
            (rc, out["success"], out["data"], out["error"]["code"], err),
            (2, False, None, code, ""),
            out,
        )
        self.assertEqual(
            set(out["error"]), {"code", "message", "recoverable", "suggested_action"}
        )
        return out["error"]

    def run_gate(self, *argv):
        self.stored = mock.Mock(get=self.quality_results)
        return super().run_gate(*argv)

    quality_results = staticmethod(jev_gate.jev_store.quality_results)

    def quality(self, *extra):
        """The exit code and output of a live ``quality`` run on the open Loopback."""
        with tempfile.TemporaryDirectory() as directory:
            index = write(directory, "index.json", INDEX)
            return run_cli(["quality", "--adr", "ADR-T-0001", "--index", index, *extra])

    def test_runs_that_share_an_answer_are_refused(self):
        """``quality`` may answer from the cache, and one answer read twice is no second measurement."""
        with Loopback(served({"*": tree_answers("quality-adr.json")})) as live:
            first, again = (self.quality()[1]["data"]["run_id"] for _ in range(2))
            self.assertEqual(len(live.bodies), 1)
            for runs in ((first, again), (first, first)):
                with self.subTest(runs=runs):
                    error = self.failed("INPUT.RUN_REPEATED", *runs)
                    self.assertIn(runs[1], error["message"])
                    self.assertIn("--no-cache", error["suggested_action"])

    def test_runs_asked_without_the_cache_are_gated(self):
        with Loopback(served({"*": tree_answers("quality-adr.json")})) as live:
            runs = [self.quality("--no-cache")[1]["data"]["run_id"] for _ in range(2)]
            self.assertEqual(len(live.bodies), 2)
            data = self.gate(*runs)
        self.assertEqual((data["runs"], data["passed"]), (2, 1))

    def test_a_run_whose_rows_and_sessions_disagree_is_a_mismatch(self):
        extra = (
            "INSERT INTO result_sessions SELECT run_id, seq, 9, session_id, "
            "role FROM result_sessions WHERE run_id = ?"
        )
        missing = "DELETE FROM result_sessions WHERE run_id = ?"
        for change in (
            extra,
            missing,
            "UPDATE results SET detail_json = '{' WHERE run_id = ?",
            "UPDATE result_runs SET summary_json = '{' WHERE run_id = ?",
            "UPDATE result_runs SET status = 'failed', summary_json = '[1]' WHERE run_id = ?",
        ):
            with (
                self.subTest(change=change),
                Loopback(served({"*": tree_answers("quality-adr.json")})),
            ):
                run_id = self.quality()[1]["data"]["run_id"]
                database = jev_gate.jev_store.open_tables().value
                try:
                    self.assertTrue(database.execute(change, [run_id])["ok"])
                    error = self.failed("INPUT.RUN_MISMATCH", run_id)
                    self.assertIn(run_id, error["message"])
                finally:
                    del database

    def test_only_a_complete_quality_run_is_gated(self):
        good = served({"*": tree_answers("quality-adr.json")})
        reply = good
        with Loopback(lambda body: reply(body)) as live:
            self.assertEqual(self.quality()[0], 0)
            reply = lambda _body: (401, {"error": "no"})  # noqa: E731
            self.assertEqual(self.quality("--no-cache")[0], 2)
            ids = dict(live.rows("SELECT status, run_id FROM result_runs"))
            data = self.gate(ids["complete"])
            self.assertEqual((data["runs"], data["passed"]), (1, 1))
            error = self.failed("INPUT.RUN_FAILED", ids["complete"], ids["failed"])
            self.assertIn("AUTH.CREDENTIALS", error["message"])
            self.assertIn(ids["failed"], error["message"])
            self.failed("INPUT.RUN_MISSING", "run-of-nobody")
            with tempfile.TemporaryDirectory() as directory:
                source = write(directory, "in.jsonl", jsonl([request_line()]))
                reply = answering(plan_answers())
                code, out = run_cli(["batch", "--input", source])
            self.assertEqual(code, 0)
            self.failed("INPUT.RUN_COMMAND", out["run_id"])

    def test_another_tools_run_is_read_as_incomplete_and_checked_by_command(self):
        run_id = "plan-anchor-run"
        with Loopback(served({"*": tree_answers("quality-adr.json")})):
            store = jev_gate.jev_store
            database = store.open_tables().value
            inserted = database.execute(
                "INSERT INTO runs (run_id, tool, mode) VALUES (?, ?, ?)",
                [run_id, "plan-anchor", "quality"],
            )
            self.assertTrue(inserted["ok"], inserted)
            del database

            read = store.read_run(run_id)
            self.assertIsInstance(read, store.Ok)
            self.assertEqual(
                read.value,
                {"command": "quality", "status": None, "summary": None, "results": []},
            )
            same_command = store.complete_run(run_id, "quality")
            different_command = store.complete_run(run_id, "batch")

        self.assertIsInstance(same_command, store.Err)
        self.assertEqual(same_command.error.code, "INPUT.RUN_FAILED")
        self.assertIsInstance(different_command, store.Err)
        self.assertEqual(different_command.error.code, "INPUT.RUN_COMMAND")

    def test_013_jev_rows_migrate_to_common_tables_and_read_back_unchanged(self):
        with Loopback(served({"*": tree_answers("quality-adr.json")})):
            run_id = self.quality()[1]["data"]["run_id"]
            store = jev_gate.jev_store
            before = store.read_run(run_id)
            self.assertIsInstance(before, store.Ok)
            database = store.open_tables().value
            old_schema = (
                """CREATE TABLE judge_jev_results (
                    run_id TEXT NOT NULL, seq INTEGER NOT NULL, item_id TEXT NOT NULL,
                    anchor_id TEXT, candidate_id TEXT, repeat INTEGER NOT NULL,
                    questions_id TEXT, questions_sha256 TEXT NOT NULL, attempts INTEGER,
                    path_json TEXT, threshold REAL, verdict TEXT, min_confidence REAL,
                    leaning TEXT, error_json TEXT, detail_json TEXT NOT NULL,
                    PRIMARY KEY (run_id, seq)) STRICT""",
                """CREATE TABLE judge_jev_result_sessions (
                    run_id TEXT NOT NULL, seq INTEGER NOT NULL, ordinal INTEGER NOT NULL,
                    session_id TEXT NOT NULL, role TEXT NOT NULL,
                    PRIMARY KEY (run_id, seq, ordinal)) STRICT""",
                """CREATE TABLE judge_jev_runs (
                    run_id TEXT NOT NULL PRIMARY KEY, repo TEXT NOT NULL, project TEXT NOT NULL,
                    status TEXT NOT NULL CHECK (status IN ('complete', 'failed', 'canceled')),
                    summary_json TEXT NOT NULL) STRICT""",
            )
            registered = database.register_schema("judge-jev", "0.1.0", old_schema)
            self.assertTrue(registered["ok"], registered)
            old_rows = (
                (
                    "INSERT INTO judge_jev_runs SELECT run_id, repo, project, status, summary_json "
                    "FROM result_runs WHERE run_id = ?",
                    [run_id],
                ),
                (
                    "INSERT INTO judge_jev_results SELECT run_id, seq, item_id, anchor_id, candidate_id, "
                    "repeat, questions_id, questions_sha256, attempts, path_json, threshold, verdict, "
                    "min_confidence, leaning, error_json, detail_json FROM results WHERE run_id = ?",
                    [run_id],
                ),
                (
                    "INSERT INTO judge_jev_result_sessions SELECT run_id, seq, ordinal, session_id, role "
                    "FROM result_sessions WHERE run_id = ?",
                    [run_id],
                ),
            )
            copied = database.execute_batch(old_rows)
            self.assertTrue(copied["ok"], copied)
            removed = database.execute_batch(
                [
                    ("DELETE FROM result_sessions WHERE run_id = ?", [run_id]),
                    ("DELETE FROM results WHERE run_id = ?", [run_id]),
                    ("DELETE FROM result_runs WHERE run_id = ?", [run_id]),
                ]
            )
            self.assertTrue(removed["ok"], removed)

            after = store.read_run(run_id)
            self.assertIsInstance(after, store.Ok)
            self.assertEqual(after.value, before.value)
            del database

    def test_usage_errors_are_validation_input(self):
        for argv in ([], ["--threshold", "2", "x.json"], ["--no-such-flag"]):
            with self.subTest(argv=argv):
                error = self.failed("VALIDATION.INPUT", *argv)
                self.assertTrue(error["message"].startswith("jev_gate.py"))
                self.assertIn("--help", error["suggested_action"])


if __name__ == "__main__":
    unittest.main()
