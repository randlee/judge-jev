"""`jev_judge.py quality`: one record from a Raptor import index, its kind's decision tree, one batch request per wave
(one per MUST / MUST NOT statement for a per-statement wave).

Answers come from answers files (keyed '<record>/<node>') or a loopback provider that serves them; Jev is never called.
What a run stored is read back through ``jev_store``.
"""

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from clock_support import FIXED_UTC, utc_clock
from jev_support import ROOT, SKILL, Loopback, sc_decidr, served
import jev_judge as jj  # noqa: E402
import jev_store  # noqa: E402

from test_jev_judge import answer, env, run_cli, write  # noqa: E402

QUESTIONS = SKILL / "assets" / "questions"


def statement(text):
    """A statement string, optionally prefixed 'Should: ' or 'MustNot: ' for its modal (default Must)."""
    modal, _, rest = text.partition(": ")
    return (
        {"modal": modal, "text": rest}
        if rest and modal in ("Should", "MustNot")
        else {"modal": "Must", "text": text}
    )


def requirement(rid, *statements, criteria=("It works.",)):
    return {
        "id": rid,
        "title": f"Title of {rid}",
        "status": "Draft",
        "requirement_statement": {
            "text": "",
            "statements": [statement(s) for s in statements],
        },
        "rationale": "Because.",
        "success_criteria": {
            "text": "",
            "acceptance_criteria": [{"text": c, "checked": False} for c in criteria],
        },
    }


INDEX = {
    "metadata": {"repository": "urn:raptor:repo:test", "files": 1, "records": 4},
    "requirements": [
        requirement(
            "REQ-T-0001",
            "The CLI MUST exit 2 on a missing file.",
            "Should: The CLI SHOULD be quick.",
            "MustNot: The CLI MUST NOT write outside the worktree.",
        ),
        requirement("REQ-T-0002", "Broken record."),
        {**requirement("NFR-T-0001", "A run MUST finish in 5 s."), "title": "Fast"},
    ],
    "decisions": [
        {
            "id": "ADR-T-0001",
            "title": "Use SQLite",
            "decision": {"text": "Store records in SQLite."},
        }
    ],
    "diagnostics": {
        "issues": [
            {
                "file": "docs/r.md",
                "line": 3,
                "column": 1,
                "rule": "MISSING_SECTION",
                "id": "REQ-T-0002",
                "message": "Found None; expected rationale.",
                "remedy": "Add the section.",
            }
        ],
        "summary": {"records": 4},
    },
}


def tree_node(node_file, node="wave-1"):
    return json.loads((QUESTIONS / node_file).read_text(encoding="utf-8"))["nodes"][
        node
    ]


def tree_answers(node_file, node="wave-1", p=0.9, **choices):
    """Answers for every question of ``node`` in a shipped tree: its first (passing) option unless named in ``choices``."""
    questions = tree_node(node_file, node)["questions"]
    return {
        qid: answer(
            choices.get(qid, next(iter(q["criteria"]))),
            p=p,
            options=list(q["criteria"]),
        )
        for qid, q in questions.items()
    }


def reason_entry(question_id, question, choice, confidence):
    """A result reason entry for an ``answer(choice, p=confidence)`` fixture answer, with every option's probability and
    the strongest option not chosen."""
    probabilities = answer(choice, p=confidence, options=list(question["criteria"]))[
        "probabilities"
    ]
    p, name = min((-p, o) for o, p in probabilities.items() if o != choice)
    runner_up = (
        {
            "choice": name,
            "probability": -p,
            "criterion": question["criteria"].get(name, ""),
        }
        if p < 0
        else None
    )
    entry = {
        "id": question_id,
        "text": question["instructions"],
        "choice": choice,
        "criterion": question["criteria"].get(choice, ""),
        "confidence": confidence,
        "probabilities": probabilities,
        "runner_up": runner_up,
    }
    # the shipped trees mark their routing-only questions (REQ-JEV-0226); the result flags them
    if question_id in tree_node("quality-req.json").get("routing", ()):
        entry["routing"] = True
    return entry


JUDGED = [
    {"index": 1, "modal": "Must", "text": "The CLI MUST exit 2 on a missing file."},
    {
        "index": 3,
        "modal": "MustNot",
        "text": "The CLI MUST NOT write outside the worktree.",
    },
]  # REQ-T-0001's MUST / MUST NOT


def never_called(*args, **kwargs):
    raise AssertionError("Jev must not be called")


class QualityCase(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.d = Path(td.name)
        self.home = self.d / "sc-agent"
        self.enterContext(
            mock.patch.dict(os.environ, {"SC_AGENT_HOME": str(self.home)})
        )
        self.index = write(self.d, "index.json", INDEX)

    def quality(self, *argv, answers=None):
        extra = (
            ["--answers-file", write(self.d, "answers.json", answers)]
            if answers is not None
            else []
        )
        with env():
            return run_cli(["quality", *argv, "--index", self.index, *extra])

    def live(self, *argv, answers):
        """``quality`` on a loopback provider that serves ``answers``: its output, and the run read back from the tables."""
        with Loopback(served(answers)):
            code, out = run_cli(["quality", *argv, "--index", self.index])
            self.assertEqual(code, 0, out)
            run = jev_store.read_run(out["data"]["run_id"])
        self.assertIsInstance(run, jj.Ok, run)
        return out, run.value


class DryRun(QualityCase):
    def test_dry_run_rejects_an_untrusted_copy_when_the_install_lock_is_corrupt(self):
        repo = self.d / "installed"
        script = repo / ".claude" / "skills" / "judge-jev" / "scripts" / "jev_judge.py"
        script.parent.mkdir(parents=True)
        script.write_text("untrusted copy\n", encoding="utf-8")
        lock = repo / ".sc" / "judge-jev" / "install-lock.json"
        lock.parent.mkdir(parents=True)
        lock.write_text("{corrupt", encoding="utf-8")
        code, out = run_cli(
            [
                "quality",
                "--req",
                "REQ-T-0001",
                "--index",
                self.index,
                "--dry-run",
                "--repository-root",
                str(repo),
            ]
        )
        self.assertEqual(
            (code, out["success"], (out.get("error") or {}).get("code")),
            (2, False, "VALIDATION.PATH"),
            out,
        )

    def test_dry_run_reports_the_tree_record_and_wave_1_request_and_writes_nothing(
        self,
    ):
        code, out = self.quality("--adr", "ADR-T-0001", "--dry-run")
        self.assertEqual((code, out["success"], out["error"]), (0, True, None), out)
        (data,) = out["data"]["results"]
        shipped = QUESTIONS / "quality-adr.json"
        self.assertEqual(
            data["tree"],
            {
                "id": "quality-adr",
                "sha256": hashlib.sha256(shipped.read_bytes()).hexdigest(),
                "source": "shipped",
                "path": "<outside-root>/quality-adr.json",
            },
        )
        self.assertEqual(
            data["record"],
            {
                "id": "ADR-T-0001",
                "kind": "adr",
                "source": {"raptor_index": f"<outside-root>/{Path(self.index).name}"},
            },
        )
        wave = data["wave"]
        self.assertEqual(wave["node"], "wave-1")
        # REQ-JEV-0209: the request carries only the record and the ADR tree's wave-1 questions
        self.assertEqual(set(wave["request"]), {"model", "state", "questions"})
        self.assertEqual(
            wave["request"]["questions"], tree_node("quality-adr.json")["questions"]
        )
        self.assertEqual(
            wave["request"]["state"],
            {
                "item": {
                    "id": "ADR-T-0001",
                    "title": "Use SQLite",
                    "text": json.dumps(
                        INDEX["decisions"][0], indent=2, ensure_ascii=False
                    ),
                }
            },
        )
        self.assertEqual(
            wave["request_bytes"], len(json.dumps(wave["request"]).encode("utf-8"))
        )
        self.assertFalse(self.home.exists())

    def test_dry_run_of_a_per_statement_wave_shows_every_statements_request(self):
        code, out = self.quality("--req", "REQ-T-0001", "--dry-run")
        self.assertEqual(code, 0, out)
        wave = out["data"]["results"][0]["wave"]
        self.assertEqual(
            (wave["node"], wave["per"]),
            ("wave-1", "statement"),
        )
        # one request per MUST / MUST NOT statement (the SHOULD at index 2 is not judged), each with all the wave's questions
        self.assertEqual([r["statement"] for r in wave["requests"]], JUDGED)
        record = INDEX["requirements"][0]
        for req, st in zip(wave["requests"], JUDGED):
            self.assertEqual(
                req["request"]["questions"], tree_node("quality-req.json")["questions"]
            )
            self.assertEqual(
                req["request"]["state"],
                {
                    "item": {
                        "id": f"REQ-T-0001.s{st['index']}",
                        "title": "Title of REQ-T-0001",
                        "text": json.dumps(
                            {"statement": st, "record": record},
                            indent=2,
                            ensure_ascii=False,
                        ),
                    }
                },
            )
            self.assertEqual(
                req["request_bytes"], len(json.dumps(req["request"]).encode("utf-8"))
            )
        self.assertFalse(self.home.exists())

    def test_each_kind_uses_its_own_tree_and_table(self):
        for flag, rid, tree_id in (
            ("--nfr", "NFR-T-0001", "quality-nfr"),
            ("--adr", "ADR-T-0001", "quality-adr"),
        ):
            code, out = self.quality(flag, rid, "--dry-run")
            (data,) = out["data"]["results"]
            self.assertEqual(
                (code, data["tree"]["id"], data["record"]["id"]), (0, tree_id, rid), out
            )
        code, out = self.quality("--adr", "REQ-T-0001", "--dry-run")
        self.assertEqual((code, out["error"]["code"]), (2, "RECORD.NOT_FOUND"))

    def test_a_request_of_any_size_is_composed(self):
        """REQ-JEV-0209: the provider decides what is too long; judge-jev refuses no size."""
        big = {**INDEX, "requirements": [requirement("REQ-T-0001", "x" * 30000)]}
        self.index = write(self.d, "big.json", big)
        code, out = self.quality("--req", "REQ-T-0001", "--dry-run")
        self.assertEqual(code, 0, out)
        (request,) = out["data"]["results"][0]["wave"]["requests"]
        self.assertGreater(request["request_bytes"], 30000)

    def test_at_least_one_record_flag(self):
        code, out = run_cli(["quality", "--index", self.index, "--dry-run"])
        self.assertEqual((code, out["error"]["code"]), (2, "VALIDATION.INPUT"))


class RecordsWithDiagnostics(QualityCase):
    def test_a_record_raptor_rejected_is_not_sent_to_jev(self):
        answers = {"*": tree_answers("quality-req.json")}
        code, out = self.quality("--req", "REQ-T-0002", answers=answers)
        self.assertEqual((code, out["error"]["code"]), (2, "RECORD.DIAGNOSTICS"))
        self.assertEqual(out["data"]["diagnostics"], INDEX["diagnostics"]["issues"])
        self.assertFalse(self.home.exists())
        code, out = self.quality("--req", "REQ-T-0002", "--dry-run")
        self.assertEqual((code, out["error"]["code"]), (2, "RECORD.DIAGNOSTICS"))


class WaveReasons(QualityCase):
    """Every wave reports each question's answer as its reason; a wave without next ends with its tree's verdict_rules."""

    def test_every_wave_1_question_is_in_the_result_with_its_text_choice_criterion_and_confidence(
        self,
    ):
        questions = tree_node("quality-adr.json")["questions"]
        answers = {
            "ADR-T-0001/wave-1": {
                **tree_answers("quality-adr.json", p=0.8),
                "alternatives": answer(
                    "named only",
                    p=0.6,
                    options=list(questions["alternatives"]["criteria"]),
                ),
            }
        }
        code, out = self.quality("--adr", "ADR-T-0001", answers=answers)
        self.assertEqual(code, 0, out)
        (result,) = out["data"]["results"]
        (wave,) = result["waves"]
        expected = {
            "context": ("problem and forces", 0.8),
            "alternatives": ("named only", 0.6),
            "consequences": ("positive and negative", 0.8),
        }
        self.assertEqual(
            wave["reason"],
            [reason_entry(qid, q, *expected[qid]) for qid, q in questions.items()],
        )
        self.assertIn(
            "Fix: add why rejected", wave["reason"][1]["criterion"]
        )  # the chosen option's fix hint is in the reason
        # what the answer held and the reason used to drop: each option's probability, and the option Jev nearly chose
        self.assertEqual(
            wave["reason"][1]["probabilities"],
            answers["ADR-T-0001/wave-1"]["alternatives"]["probabilities"],
        )
        self.assertEqual(
            wave["reason"][1]["runner_up"],
            {
                "choice": "named with reasons rejected",
                "probability": 0.2,
                "criterion": questions["alternatives"]["criteria"][
                    "named with reasons rejected"
                ],
            },
        )
        self.assertEqual(
            (wave["node"], wave["next"], wave["verdict"]), ("wave-1", None, "no")
        )
        self.assertEqual((result["verdict"], result["path"]), ("no", ["wave-1"]))

    def test_the_verdict_comes_from_the_trees_rule(self):
        cases = (
            ({}, "yes"),
            ({"context": "background only"}, "no"),
            ({"consequences": "positive only"}, "no"),
            ({"alternatives": "none", "context": "missing"}, "no"),
        )
        for choices, verdict in cases:
            answers = {"ADR-T-0001/wave-1": tree_answers("quality-adr.json", **choices)}
            code, out = self.quality("--adr", "ADR-T-0001", answers=answers)
            self.assertEqual(code, 0, out)
            self.assertEqual(out["data"]["results"][0]["verdict"], verdict, choices)

    def test_fixed_answers_compose_the_same_request_every_run(self):
        answers = {"*": tree_answers("quality-req.json")}
        requests = []
        for _ in range(2):
            _out, run = self.live("--req", "REQ-T-0001", answers=answers)
            requests.append(
                [s["request"] for row in run["results"] for s in row["sessions"]]
            )
        self.assertEqual(len(requests[0]), 2)
        self.assertEqual(requests[0], requests[1])

    def test_the_tables_hold_the_wave_with_its_request_answers_verdict_tree_id_and_digest(
        self,
    ):
        answers = {
            "ADR-T-0001/wave-1": tree_answers(
                "quality-adr.json", consequences="missing"
            )
        }
        out, run = self.live("--adr", "ADR-T-0001", answers=answers)
        (result,) = out["data"]["results"]
        self.assertEqual(
            (run["command"], run["status"], run["summary"]),
            ("quality", "complete", {"records": 1}),
        )
        (row,) = run["results"]
        self.assertEqual(
            (
                row["item_id"],
                row["questions_id"],
                row["questions_sha256"],
                row["attempts"],
                row["error"],
                row["verdict"],
                row["path"],
            ),
            (
                "ADR-T-0001",
                "quality-adr",
                result["tree"]["sha256"],
                1,
                None,
                "no",
                ["wave-1"],
            ),
        )
        (session,) = row["sessions"]
        self.assertEqual(
            (session["role"], session["model"]), ("wave-1", Loopback.model)
        )
        self.assertEqual(
            jj.decidr_client.json_answers(session["answers"]),
            answers["ADR-T-0001/wave-1"],
        )
        self.assertEqual(
            session["request"]["questions"], tree_node("quality-adr.json")["questions"]
        )
        (wave,) = row["detail"]["waves"]
        self.assertEqual(
            (wave["node"], wave["next"], wave["verdict"]), ("wave-1", None, "no")
        )

    def test_a_stored_run_reads_back_as_the_result_the_command_printed(self):
        """The reasons are not stored: they are rebuilt from the session rows, their questions by id."""
        answers = {
            "*": tree_answers("quality-req.json"),
            "REQ-T-0001.s3/wave-1": tree_answers("quality-req.json", obligations="2"),
            "REQ-T-0001.s3/wave-2": tree_answers(
                "quality-req.json", "wave-2", joined_by="and-list"
            ),
            "ADR-T-0001/wave-1": tree_answers("quality-adr.json", p=0.7),
        }
        with Loopback(served(answers)) as live:
            code, out = run_cli(
                "quality --req REQ-T-0001 --adr ADR-T-0001 --index".split()
                + [self.index]
            )
            self.assertEqual(code, 0, out)
            stored = jev_store.quality_results(out["data"]["run_id"])
            asked = {id for (id,) in live.rows("SELECT session_id FROM responses")}
        expected = {r["record"]["id"]: r for r in out["data"]["results"]}
        for result in expected.values():
            for wave in result["waves"]:
                for reason in (
                    [r["answers"] for r in wave["reason"]]
                    if wave.get("per")
                    else [wave["reason"]]
                ):
                    reason.sort(key=lambda entry: entry["id"])
        results, sessions = stored.value
        self.assertEqual(results, expected)
        self.assertEqual(sessions, asked)

    def test_a_record_named_twice_is_asked_twice(self):
        argv = "quality --adr ADR-T-0001 --adr ADR-T-0001 --index".split()
        with Loopback(served({"*": tree_answers("quality-adr.json")})) as live:
            code, out = run_cli([*argv, self.index])
        self.assertEqual((code, len(out["data"]["results"])), (0, 2), out)
        self.assertEqual(len(live.bodies), 2)
        self.assertEqual(live.bodies[0], live.bodies[1])

    def test_a_wave_without_an_answer_is_exit_2_with_the_path_so_far(self):
        answers = {
            "ADR-T-0001/wave-1": [
                {"__error__": "DECIDR.OVERLOADED"},
                {"__error__": "DECIDR.OVERLOADED"},
            ]
        }
        code, out = self.quality("--adr", "ADR-T-0001", answers=answers)
        self.assertEqual(
            (code, out["success"], out["error"]["code"]),
            (2, False, "DECIDR.OVERLOADED"),
        )
        self.assertEqual(
            (out["data"]["path"], out["data"]["results"]), (["wave-1"], [])
        )
        self.assertEqual(out["data"]["tree"]["id"], "quality-adr")

    def test_live_client_auth_error_is_typed(self):
        with Loopback(lambda _body: (401, {"error": "no"})) as live:
            code, out = run_cli(
                ["quality", "--req", "REQ-T-0001", "--index", self.index]
            )
            ended = live.rows("SELECT status, summary_json FROM judge_jev_runs")
            verdicts = live.rows("SELECT count(*) FROM judge_jev_results")
        self.assertEqual((code, out["error"]["code"]), (2, "AUTH.CREDENTIALS"))
        self.assertTrue(out["error"]["suggested_action"])
        ((status, summary),) = ended
        self.assertEqual((status, verdicts), ("failed", [[0]]))
        self.assertEqual(json.loads(summary)["error"], out["error"])


class SeveralRecords(QualityCase):
    def test_one_invocation_judges_every_named_record_on_one_run(self):
        answers = {
            "*": tree_answers("quality-req.json"),
            "NFR-T-0001.s1/wave-1": tree_answers(
                "quality-nfr.json", checkable="needs a measure"
            ),
            "ADR-T-0001/wave-1": tree_answers("quality-adr.json"),
        }
        code, out = self.quality(
            "--req",
            "REQ-T-0001",
            "--adr",
            "ADR-T-0001",
            "--nfr",
            "NFR-T-0001",
            answers=answers,
        )
        self.assertEqual(code, 0, out)
        results = out["data"]["results"]
        self.assertEqual(
            [(r["record"]["id"], r["tree"]["id"], r["verdict"]) for r in results],
            [
                ("REQ-T-0001", "quality-req", "yes"),
                ("ADR-T-0001", "quality-adr", "yes"),
                ("NFR-T-0001", "quality-nfr", "no"),
            ],
        )
        self.assertIsNone(out["data"]["run_id"])  # answers from a file: no run
        live, run = self.live(
            "--req",
            "REQ-T-0001",
            "--adr",
            "ADR-T-0001",
            "--nfr",
            "NFR-T-0001",
            answers=answers,
        )
        self.assertEqual(
            [(r["record"]["id"], r["verdict"]) for r in live["data"]["results"]],
            [(r["record"]["id"], r["verdict"]) for r in results],
        )
        self.assertEqual(
            [(row["item_id"], row["verdict"]) for row in run["results"]],
            [("REQ-T-0001", "yes"), ("ADR-T-0001", "yes"), ("NFR-T-0001", "no")],
        )

    def test_every_record_is_checked_before_the_first_call(self):
        answers = {"*": tree_answers("quality-req.json")}
        code, out = self.quality(
            "--req", "REQ-T-0001", "--req", "REQ-T-0002", answers=answers
        )
        self.assertEqual(
            (code, out["error"]["code"], out["data"]["record"]["id"]),
            (2, "RECORD.DIAGNOSTICS", "REQ-T-0002"),
        )
        self.assertFalse(self.home.exists())


class TreeOverride(QualityCase):
    TREE = {
        "id": "variant-7",
        "start": "w1",
        "nodes": {
            "w1": {
                "questions": {
                    "q1": {
                        "type": "choice",
                        "instructions": "Is `item.text` short?",
                        "criteria": {
                            "yes": "short",
                            "no": "long",
                            "unclear": "cannot tell",
                        },
                    }
                },
                "next": [{"when": {"q1": "no"}, "goto": "long"}, {"goto": "w2"}],
            },
            "w2": {
                "questions": {
                    "q2": {
                        "type": "choice",
                        "instructions": "Is `item.text` plain?",
                        "criteria": {
                            "yes": "plain",
                            "no": "dense",
                            "unclear": "cannot tell",
                        },
                    }
                },
                "verdict_rules": [
                    {"any": {"q2": "no"}, "verdict": "no"},
                    {"verdict": "yes"},
                ],
            },
            "long": {"verdict": "no"},
        },
    }

    def test_a_variation_is_a_file(self):
        path = write(self.d, "variant.json", self.TREE)
        code, out = self.quality(
            "--req", "REQ-T-0001", "--questions", path, "--dry-run"
        )
        self.assertEqual(code, 0, out)
        (data,) = out["data"]["results"]
        self.assertEqual(
            data["tree"],
            {
                "id": "variant-7",
                "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                "source": "override",
                "path": "<outside-root>/variant.json",
            },
        )
        self.assertEqual(
            data["wave"]["request"]["questions"], self.TREE["nodes"]["w1"]["questions"]
        )
        code, out = self.quality(
            "--req",
            "REQ-T-0001",
            "--questions",
            path,
            answers={"w1": {"q1": answer("no")}},
        )
        (data,) = out["data"]["results"]
        self.assertEqual(
            (code, data["verdict"], data["path"]), (0, "no", ["w1", "long"]), out
        )

    def test_answers_select_the_next_wave_and_every_wave_reports_its_reason(self):
        path = write(self.d, "variant.json", self.TREE)
        code, out = self.quality(
            "--req",
            "REQ-T-0001",
            "--questions",
            path,
            answers={"w1": {"q1": answer("yes")}, "w2": {"q2": answer("no", p=0.7)}},
        )
        self.assertEqual(code, 0, out)
        (data,) = out["data"]["results"]
        self.assertEqual((data["verdict"], data["path"]), ("no", ["w1", "w2"]))
        self.assertEqual(
            [(w["node"], w["next"], w["verdict"], w["reason"]) for w in data["waves"]],
            [
                (
                    "w1",
                    "w2",
                    None,
                    [
                        reason_entry(
                            "q1",
                            self.TREE["nodes"]["w1"]["questions"]["q1"],
                            "yes",
                            0.9,
                        )
                    ],
                ),
                (
                    "w2",
                    None,
                    "no",
                    [
                        reason_entry(
                            "q2", self.TREE["nodes"]["w2"]["questions"]["q2"], "no", 0.7
                        )
                    ],
                ),
            ],
        )
        self.assertEqual(
            data["waves"][1]["reason"][0]["runner_up"],
            {"choice": "unclear", "probability": 0.15, "criterion": "cannot tell"},
        )

    def test_malformed_trees_are_typed_errors(self):
        w1, w2 = self.TREE["nodes"]["w1"], self.TREE["nodes"]["w2"]

        def nodes(**changed):
            return {**self.TREE, "nodes": {**self.TREE["nodes"], **changed}}

        bad = {
            "start missing": {**self.TREE, "start": "nope"},
            "goto missing": nodes(w1={**w1, "next": [{"goto": "nope"}]}),
            "when names no question": nodes(
                w1={**w1, "next": [{"when": {"zz": "no"}, "goto": "long"}]}
            ),
            "start is a leaf": {**self.TREE, "start": "long"},
            "next and verdict_rules": nodes(w2={**w2, "next": [{"goto": "long"}]}),
            "neither next nor verdict_rules": nodes(w2={"questions": w2["questions"]}),
            "verdict rule names no question": nodes(
                w2={**w2, "verdict_rules": [{"any": {"zz": "no"}, "verdict": "no"}]}
            ),
            "verdict rule without a verdict": nodes(
                w2={**w2, "verdict_rules": [{"any": {"q2": "no"}}]}
            ),
            "all names no question": nodes(
                w2={**w2, "verdict_rules": [{"all": {"zz": "no"}, "verdict": "no"}]}
            ),
            "empty choice list": nodes(
                w2={**w2, "verdict_rules": [{"any": {"q2": []}, "verdict": "no"}]}
            ),
            "per is not statement": nodes(
                w1={
                    **w1,
                    "per": "record",
                    "statements": "requirement_statement.statements",
                }
            ),
            "per without statements": nodes(w1={**w1, "per": "statement"}),
            "statements without per": nodes(
                w1={**w1, "statements": "requirement_statement.statements"}
            ),
            "modals not a list": nodes(
                w1={**w1, "per": "statement", "statements": "a.b", "modals": 3}
            ),
        }
        for name, tree in bad.items():
            code, out = self.quality(
                "--req",
                "REQ-T-0001",
                "--questions",
                write(self.d, "bad.json", tree),
                "--dry-run",
            )
            self.assertEqual((code, out["error"]["code"]), (2, "QUALITY.TREE"), name)
        code, out = self.quality(
            "--req", "REQ-T-0001", "--questions", str(self.d / "none.json"), "--dry-run"
        )
        self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MISSING"))

    def test_answers_that_loop_or_match_no_rule_are_typed_errors(self):
        w1, w2 = self.TREE["nodes"]["w1"], self.TREE["nodes"]["w2"]
        loop = {
            **self.TREE,
            "nodes": {**self.TREE["nodes"], "w1": {**w1, "next": [{"goto": "w1"}]}},
        }
        code, out = self.quality(
            "--req",
            "REQ-T-0001",
            "--questions",
            write(self.d, "loop.json", loop),
            answers={"w1": {"q1": answer("yes")}},
        )
        self.assertEqual((code, out["error"]["code"]), (2, "QUALITY.TREE"))
        narrow = {
            **self.TREE,
            "nodes": {
                **self.TREE["nodes"],
                "w1": {**w1, "next": [{"when": {"q1": "no"}, "goto": "long"}]},
            },
        }
        code, out = self.quality(
            "--req",
            "REQ-T-0001",
            "--questions",
            write(self.d, "narrow.json", narrow),
            answers={"w1": {"q1": answer("yes")}},
        )
        self.assertEqual((code, out["error"]["code"]), (2, "QUALITY.TREE"))
        no_verdict = {
            **self.TREE,
            "nodes": {
                **self.TREE["nodes"],
                "w2": {**w2, "verdict_rules": [{"any": {"q2": "no"}, "verdict": "no"}]},
            },
        }
        code, out = self.quality(
            "--req",
            "REQ-T-0001",
            "--questions",
            write(self.d, "nv.json", no_verdict),
            answers={"w1": {"q1": answer("yes")}, "w2": {"q2": answer("yes")}},
        )
        self.assertEqual((code, out["error"]["code"]), (2, "QUALITY.TREE"))


class QaFindings(QualityCase):
    def test_every_error_after_the_tree_loads_names_the_record_and_the_tree(self):
        tree = {
            "id": "quality-req",
            "sha256": hashlib.sha256(
                (QUESTIONS / "quality-req.json").read_bytes()
            ).hexdigest(),
            "source": "shipped",
            "path": "<outside-root>/quality-req.json",
        }

        def refs(rid):
            return {
                "record": {
                    "id": rid,
                    "kind": "req",
                    "source": {
                        "raptor_index": f"<outside-root>/{Path(self.index).name}"
                    },
                },
                "tree": tree,
            }

        code, out = self.quality("--req", "REQ-T-0002", "--dry-run")
        self.assertEqual((code, out["error"]["code"]), (2, "RECORD.DIAGNOSTICS"))
        self.assertEqual(
            {k: out["data"][k] for k in ("record", "tree")}, refs("REQ-T-0002")
        )
        code, out = self.quality("--req", "REQ-T-9999", "--dry-run")
        self.assertEqual(
            (code, out["error"]["code"], out["data"]),
            (2, "RECORD.NOT_FOUND", refs("REQ-T-9999")),
        )
        refused = {"ok": False, "error": jj.ClientError("DECIDR.CONFIG", "no run")}
        with mock.patch.object(jj.decidr_client, "open_run", return_value=refused):
            code, out = self.quality("--req", "REQ-T-0001")
        self.assertEqual(
            (code, out["error"]["code"], out["data"]),
            (2, "DECIDR.CONFIG", refs("REQ-T-0001")),
        )

    def test_a_crlf_checkout_of_a_tree_has_the_lf_digest(self):
        self.assertIn(
            "*.json text eol=lf",
            (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines(),
        )
        lf = (QUESTIONS / "quality-req.json").read_bytes().replace(b"\r\n", b"\n")
        crlf = self.d / "crlf.json"
        crlf.write_bytes(lf.replace(b"\n", b"\r\n"))
        code, out = self.quality(
            "--req", "REQ-T-0001", "--questions", str(crlf), "--dry-run"
        )
        self.assertEqual(code, 0, out)
        self.assertEqual(
            out["data"]["results"][0]["tree"]["sha256"], hashlib.sha256(lf).hexdigest()
        )

    def test_a_rule_that_is_not_an_object_is_quality_tree(self):
        w1, w2 = TreeOverride.TREE["nodes"]["w1"], TreeOverride.TREE["nodes"]["w2"]
        for name, nodes in (
            ("next", {"w1": {**w1, "next": ["oops"]}}),
            ("verdict_rules", {"w2": {**w2, "verdict_rules": ["oops"]}}),
        ):
            tree = {
                **TreeOverride.TREE,
                "nodes": {**TreeOverride.TREE["nodes"], **nodes},
            }
            code, out = self.quality(
                "--req",
                "REQ-T-0001",
                "--questions",
                write(self.d, "bad.json", tree),
                "--dry-run",
            )
            self.assertEqual((code, out["error"]["code"]), (2, "QUALITY.TREE"), name)

    def test_modals_as_a_string_is_quality_tree(self):
        tree = json.loads((QUESTIONS / "quality-req.json").read_text(encoding="utf-8"))
        tree["nodes"]["wave-1"]["modals"] = (
            "MustNot"  # a string: "Must" in "MustNot" would match by substring
        )
        code, out = self.quality(
            "--req",
            "REQ-T-0001",
            "--questions",
            write(self.d, "bad.json", tree),
            "--dry-run",
        )
        self.assertEqual((code, out["error"]["code"]), (2, "QUALITY.TREE"), out)

    def test_an_override_tree_of_another_kind_is_refused(self):
        code, out = self.quality(
            "--req",
            "REQ-T-0001",
            "--questions",
            str(QUESTIONS / "quality-adr.json"),
            "--dry-run",
        )
        self.assertEqual((code, out["error"]["code"]), (2, "QUALITY.TREE"), out)

    def test_an_empty_record_id_is_validation_input(self):
        # Python 3.12+ argparse accepts `--req ""` (3.11 refuses it), so cmd_quality gets every id empty
        args = jj.build_parser().parse_args(
            ["quality", "--req", "REQ-T-0001", "--index", self.index, "--dry-run"]
        )
        args.req = [""]
        got = jj.cmd_quality(args)
        self.assertIsInstance(got, jj.Err)
        self.assertEqual(got.error.code, "VALIDATION.INPUT")


class PerStatement(QualityCase):
    """A per-statement wave: one request per MUST / MUST NOT statement, a reason per statement, rules over statements."""

    def judge(
        self, s1=None, s3=None, flag="--req", rid="REQ-T-0001", tree="quality-req.json"
    ):
        """Each statement's choices apply to whichever wave asks that question (wave-1, or wave-2 for joined_by)."""
        answers = {
            f"{rid}.s1/wave-1": tree_answers(tree, **(s1 or {})),
            f"{rid}.s3/wave-1": tree_answers(tree, p=0.7, **(s3 or {})),
            f"{rid}.s1/wave-2": tree_answers(tree, "wave-2", **(s1 or {})),
            f"{rid}.s3/wave-2": tree_answers(tree, "wave-2", p=0.7, **(s3 or {})),
        }
        code, out = self.quality(flag, rid, answers=answers)
        self.assertEqual(code, 0, out)
        return out["data"]["results"][0]

    def test_one_request_per_must_and_must_not_statement_each_with_every_question(self):
        out, run = self.live(
            "--req", "REQ-T-0001", answers={"*": tree_answers("quality-req.json")}
        )
        (wave,) = out["data"]["results"][0]["waves"]
        self.assertEqual(
            wave["request_ids"],
            ["quality/REQ-T-0001.s1/wave-1/r1", "quality/REQ-T-0001.s3/wave-1/r1"],
        )
        sessions = run["results"][0]["sessions"]
        self.assertEqual(
            [s["request"]["state"]["item"]["id"] for s in sessions],
            ["REQ-T-0001.s1", "REQ-T-0001.s3"],
        )
        for session in sessions:
            self.assertEqual(
                session["request"]["questions"],
                tree_node("quality-req.json")["questions"],
            )

    def test_the_reason_lists_each_statement_with_every_questions_choice_criterion_and_confidence(
        self,
    ):
        result = self.judge(s3={"obligations": "2", "joined_by": "and-list"})
        wave, wave2 = result["waves"]
        questions = tree_node("quality-req.json")["questions"]
        questions2 = tree_node("quality-req.json", "wave-2")["questions"]
        s3 = {"obligations": "2", "joined_by": "and-list"}
        self.assertEqual(
            wave["reason"],
            [
                {
                    "statement": JUDGED[0],
                    "answers": [
                        reason_entry(
                            q, questions[q], next(iter(questions[q]["criteria"])), 0.9
                        )
                        for q in questions
                    ],
                },
                {
                    "statement": JUDGED[1],
                    "answers": [
                        reason_entry(
                            q,
                            questions[q],
                            s3.get(q, next(iter(questions[q]["criteria"]))),
                            0.7,
                        )
                        for q in questions
                    ],
                },
            ],
        )
        # wave-2 asks joined_by of the statement with two or more obligations only
        self.assertEqual(
            wave2["reason"],
            [
                {
                    "statement": JUDGED[1],
                    "answers": [
                        reason_entry(q, questions2[q], s3[q], 0.7) for q in questions2
                    ],
                }
            ],
        )
        self.assertIn(
            "Fix: split into one statement per item",
            wave2["reason"][0]["answers"][0]["criterion"],
        )
        self.assertEqual(
            (wave["per"], wave["matched_statements"], wave["next"], wave["verdict"]),
            ("statement", [3], "wave-2", None),
        )
        self.assertEqual(
            (
                wave2["per"],
                wave2["matched_statements"],
                wave2["verdict"],
                result["verdict"],
            ),
            ("statement", [3], "no", "no"),
        )
        self.assertEqual(
            wave["request_ids"],
            ["quality/REQ-T-0001.s1/wave-1/r1", "quality/REQ-T-0001.s3/wave-1/r1"],
        )
        self.assertEqual(wave2["request_ids"], ["quality/REQ-T-0001.s3/wave-2/r1"])

    def test_the_verdict_fires_when_any_one_statement_matches_a_rule(self):
        # each case: the verdict, the path, and each wave's (node, matched statements)
        cases = (
            ({}, {}, "yes", ["wave-1", "yes"], [("wave-1", [1, 3])]),
            (
                {},
                {"obligations": "2", "joined_by": "alternatives"},
                "no",
                ["wave-1", "wave-2"],
                [("wave-1", [3]), ("wave-2", [3])],
            ),
            (
                {"obligations": "4+", "joined_by": "obligation+rationale"},
                {},
                "no",
                ["wave-1", "wave-2"],
                [("wave-1", [1]), ("wave-2", [1])],
            ),
            # a fix-needing join counts only with two or more obligations (joined_by is not even asked with one),
            # and a condition is not a second one
            (
                {"obligations": "1", "joined_by": "and-list"},
                {},
                "yes",
                ["wave-1", "yes"],
                [("wave-1", [1, 3])],
            ),
            (
                {"obligations": "2", "joined_by": "condition+obligation"},
                {},
                "yes",
                ["wave-1", "wave-2"],
                [("wave-1", [1]), ("wave-2", [1])],
            ),
            # term is not gated (REQ-JEV-0226): a d_term_kind diagnostic naming a weak term never fails a statement
            (
                {"d_term_kind": "vague qualifier"},
                {"d_term_kind": "undefined acronym"},
                "yes",
                ["wave-1", "yes"],
                [("wave-1", [1, 3])],
            ),
            # old check none / needs a measure -> checkable no / needs a measure
            (
                {"checkable": "no", "d_check_method": "none"},
                {"checkable": "needs a measure", "d_check_method": "needs a measure"},
                "no",
                ["wave-1", "no"],
                [("wave-1", [1, 3])],
            ),
            # old check CLI run / inspection or grep -> checkable yes
            (
                {"checkable": "yes", "d_check_method": "CLI run"},
                {"checkable": "yes", "d_check_method": "inspection or grep"},
                "yes",
                ["wave-1", "yes"],
                [("wave-1", [1, 3])],
            ),
        )
        for s1, s3, verdict, path, waves in cases:
            result = self.judge(s1, s3)
            self.assertEqual(
                (
                    result["verdict"],
                    result["path"],
                    [(w["node"], w["matched_statements"]) for w in result["waves"]],
                ),
                (verdict, path, waves),
                (s1, s3),
            )

    def test_nfr_uses_the_same_per_statement_questions(self):
        answers = {
            "NFR-T-0001.s1/wave-1": tree_answers(
                "quality-nfr.json", checkable="needs a measure"
            )
        }
        code, out = self.quality("--nfr", "NFR-T-0001", answers=answers)
        self.assertEqual(code, 0, out)
        result = out["data"]["results"][0]
        (wave,) = result["waves"]
        self.assertEqual(
            (
                wave["next"],
                wave["matched_statements"],
                wave["reason"][0]["statement"]["text"],
            ),
            ("no", [1], "A run MUST finish in 5 s."),
        )
        self.assertEqual((result["verdict"], result["path"]), ("no", ["wave-1", "no"]))
        self.assertEqual(
            [e["id"] for e in wave["reason"][0]["answers"]],
            list(tree_node("quality-nfr.json")["questions"]),
        )

    def test_the_tables_hold_every_statements_request_and_answers(self):
        answers = {
            "REQ-T-0001.s1/wave-1": tree_answers("quality-req.json"),
            "REQ-T-0001.s3/wave-1": tree_answers("quality-req.json", checkable="no"),
        }
        _out, run = self.live("--req", "REQ-T-0001", answers=answers)
        (row,) = run["results"]
        self.assertEqual(
            [
                json.loads(s["request"]["state"]["item"]["text"])["statement"]
                for s in row["sessions"]
            ],
            JUDGED,
        )
        self.assertEqual(
            [jj.decidr_client.json_answers(s["answers"]) for s in row["sessions"]],
            [answers["REQ-T-0001.s1/wave-1"], answers["REQ-T-0001.s3/wave-1"]],
        )
        (wave,) = row["detail"]["waves"]
        self.assertEqual(
            (
                wave["request_ids"],
                wave["matched_statements"],
                wave["next"],
                wave["verdict"],
            ),
            (
                ["quality/REQ-T-0001.s1/wave-1/r1", "quality/REQ-T-0001.s3/wave-1/r1"],
                [3],
                "no",
                None,
            ),
        )
        self.assertEqual((row["verdict"], row["path"]), ("no", ["wave-1", "no"]))

    def test_a_statement_without_an_answer_names_the_statement(self):
        answers = {
            "REQ-T-0001.s1/wave-1": tree_answers("quality-req.json"),
            "REQ-T-0001.s3/wave-1": [
                {"__error__": "DECIDR.OVERLOADED"},
                {"__error__": "DECIDR.OVERLOADED"},
            ],
        }
        code, out = self.quality("--req", "REQ-T-0001", answers=answers)
        self.assertEqual((code, out["error"]["code"]), (2, "DECIDR.OVERLOADED"))
        self.assertIn("statement 3", out["error"]["message"])
        self.assertEqual(
            (out["data"]["statement"], out["data"]["path"]), (JUDGED[1], ["wave-1"])
        )

    def test_a_record_without_judged_statements_is_a_typed_error(self):
        for record in (
            requirement("REQ-T-0001", "Should: It SHOULD be quick."),
            {"id": "REQ-T-0001", "title": "No statements field"},
        ):
            self.index = write(self.d, "idx.json", {**INDEX, "requirements": [record]})
            code, out = self.quality("--req", "REQ-T-0001", "--dry-run")
            self.assertEqual(
                (code, out["error"]["code"], out["data"]["record"]["id"]),
                (2, "RECORD.STATEMENTS", "REQ-T-0001"),
                out,
            )


class ShippedTrees(unittest.TestCase):
    def test_one_draft_wave_1_only_tree_per_kind_that_loads(self):
        for kind in ("req", "adr", "nfr"):
            tree = jj.load_quality_tree(kind)
            self.assertIsInstance(tree, jj.Ok, kind)
            raw = json.loads(
                (QUESTIONS / f"quality-{kind}.json").read_text(encoding="utf-8")
            )
            note, nodes = (
                ("wave-1 wording approved by Rand Lee, 2026-11-08", ["wave-1"])
                if kind == "adr"
                else (
                    "gate questions obligations and checkable, then joined_by as a second step: wording set by Rand Lee in issue #137, 2026-11-25; "
                    "term removed from the gate by Rand Lee in issue #170, 2026-12-02 (REQ-JEV-0226); "
                    "obligation counting clarified by Rand Lee via arch-ai, 2026-12-09 (agt-yvfja)",
                    ["wave-1", "wave-2", "yes", "no"],
                )
            )
            self.assertEqual(
                (raw["id"], raw["approved"], raw["note"], raw["version"]),
                (f"quality-{kind}", True, note, 1),
            )
            self.assertEqual((raw["start"], list(raw["nodes"])), ("wave-1", nodes))

    def test_req_and_nfr_ask_wave_1_and_wave_2_questions_per_statement_and_adr_three_per_record(
        self,
    ):
        wave_1 = {
            "obligations": ["1", "2", "3", "4+"],
            "checkable": ["yes", "needs a measure", "no"],
            "d_term_kind": [
                "none",
                "project term defined in a linked record",
                "project term defined nowhere",
                "vague qualifier",
                "undefined acronym",
            ],
            "d_check_method": [
                "unit test",
                "CLI run",
                "inspection or grep",
                "needs a measure",
                "none",
            ],
        }
        wave_2 = {
            "joined_by": [
                "none",
                "and-list",
                "condition+obligation",
                "alternatives",
                "obligation+rationale",
            ]
        }
        for kind in ("req", "nfr"):
            for name, options, only_matched in (
                ("wave-1", wave_1, None),
                ("wave-2", wave_2, True),
            ):
                node = tree_node(f"quality-{kind}.json", name)
                self.assertEqual(
                    (
                        node["per"],
                        node["statements"],
                        node["modals"],
                        node.get("only_matched"),
                    ),
                    (
                        "statement",
                        "requirement_statement.statements",
                        ["Must", "MustNot"],
                        only_matched,
                    ),
                )
                self.assertEqual(
                    {qid: list(q["criteria"]) for qid, q in node["questions"].items()},
                    options,
                )
            self.assertEqual(
                tree_node(f"quality-{kind}.json")["next"],
                [
                    {"when": {"checkable": ["needs a measure", "no"]}, "goto": "no"},
                    {"when": {"obligations": ["2", "3", "4+"]}, "goto": "wave-2"},
                    {"goto": "yes"},
                ],
            )
            # the failing gate choices of wave-1 carry no fix hint; their diagnostics do
            diag = tree_node(f"quality-{kind}.json")["questions"]
            for qid, choice in (
                ("d_term_kind", "project term defined nowhere"),
                ("d_term_kind", "vague qualifier"),
                ("d_term_kind", "undefined acronym"),
                ("d_check_method", "needs a measure"),
                ("d_check_method", "none"),
            ):
                self.assertIn(
                    "Fix:", diag[qid]["criteria"][choice], (kind, qid, choice)
                )
        node = tree_node("quality-adr.json")
        self.assertNotIn("per", node)
        self.assertEqual(
            {qid: list(q["criteria"]) for qid, q in node["questions"].items()},
            {
                "context": ["problem and forces", "background only", "missing"],
                "alternatives": ["named with reasons rejected", "named only", "none"],
                "consequences": ["positive and negative", "positive only", "missing"],
            },
        )
        for kind, name in (
            ("req", "wave-2"),
            ("nfr", "wave-2"),
            ("adr", "wave-1"),
        ):  # every option a `no` verdict rule names carries its fix hint
            node = tree_node(f"quality-{kind}.json", name)
            for rule in node["verdict_rules"]:
                if rule["verdict"] != "no":
                    continue
                for qid, choices in {
                    **rule.get("all", {}),
                    **rule.get("any", {}),
                }.items():
                    for choice in choices:
                        if (
                            qid != "obligations"
                        ):  # counts need no fix of their own; the join says what to do
                            self.assertIn(
                                "Fix:",
                                node["questions"][qid]["criteria"][choice],
                                (kind, qid, choice),
                            )

    def test_an_anchorless_line_matches_the_batch_schemas(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        record = INDEX["requirements"][0]
        node = jj.load_quality_tree("req").value.nodes["wave-1"]
        line = jj.wave_line(
            record, "wave-1", node, JUDGED[1]
        )  # a per-statement line is a plain anchorless batch line
        settings = jj.quality_settings(False)
        job = jj.batch_jobs(line, 1, settings, {}).value[0]
        (outcome,) = jj.judge_batch(
            [line], settings, {"*": tree_answers("quality-req.json")}, None
        ).value
        self.assertEqual((outcome.job.anchor_id, outcome.line["verdict"]), (None, None))
        self.assertEqual(outcome.line["request_id"], "quality/REQ-T-0001.s3/wave-1/r1")
        self.assertEqual(job.request_id, outcome.line["request_id"])
        wheel = Path(sc_decidr().module.__file__).parent / "templates"
        for path, value in (
            (SKILL / "assets" / "schemas" / "jev-batch-request.schema.json", line),
            (wheel / "jev-batch-result.schema.json", outcome.line),
        ):
            jsonschema.Draft202012Validator(
                json.loads(path.read_text(encoding="utf-8"))
            ).validate(value)


if __name__ == "__main__":
    unittest.main()
