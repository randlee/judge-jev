"""Record comparison: controlled answers, exact packing boundaries, no live calls."""

import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from jev_support import SKILL
import jev_judge as jj
from test_jev_judge import run_cli, typed_answers, write
from test_quality import requirement

A, B, N, D = "REQ-T-0001", "REQ-T-0002", "NFR-T-0001", "ADR-T-0001"
INDEX = {
    "metadata": {"repository": "urn:raptor:repo:test", "files": 1, "records": 4},
    "requirements": [
        requirement(A, "The CLI MUST write every completed request."),
        requirement(
            B,
            "The CLI MUST log success.",
            "Should: Logs SHOULD be short.",
            "MustNot: The CLI MUST NOT log a failure.",
        ),
        requirement(N, "The CLI MUST finish in five seconds."),
    ],
    "decisions": [{"id": D, "title": "Storage", "decision": {"text": "Use SQLite."}}],
    "diagnostics": {"issues": []},
}
INDEX["requirements"][0]["requirement_statement"]["text"] = (
    "Definitions: completed includes failures."
)
INDEX["requirements"][1]["requirement_statement"]["text"] = (
    "Definitions: log means append a row."
)
INDEX["requirements"][1]["requirement_statement"]["statements"].append(
    {"modal": "May", "text": "The CLI MAY rotate the log."}
)


def answer_maps(questions):
    result = {}
    for qid, question in questions.items():
        choices = list(question["criteria"])
        probabilities = (
            {"yes": 0.25, "no": 0.75}
            if qid.endswith("_restates")
            else dict(zip(jj.CROSSCHECK_RELATIONS, (0.1, 0.2, 0.4, 0.1, 0.2)))
        )
        choice = max(choices, key=probabilities.__getitem__)
        result[qid] = {
            "type": "choice",
            "choice": choice,
            "confidence": 0.99,
            "probabilities": probabilities,
        }
    return result


class Crosscheck(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        patch = mock.patch.dict(
            os.environ,
            {
                "HOME": str(self.root),
                "USERPROFILE": str(self.root),
                "JUDGE_JEV_LOG_ROOT": str(self.root / "logs"),
                "PATH": os.environ.get("PATH", ""),
            },
            clear=True,
        )
        patch.start()
        self.addCleanup(patch.stop)
        self.index = write(self.root, "index.json", INDEX)
        self.template = json.loads(
            (SKILL / "assets/questions/crosscheck.json").read_text()
        )

    def cli(self, *extra, dry=True):
        with (
            mock.patch.object(jj.decidr_client, "call_result") as single,
            mock.patch.object(jj.decidr_client, "call_batch_results") as batch,
        ):
            code, output = run_cli(
                [
                    "crosscheck",
                    "--req",
                    A,
                    "--index",
                    self.index,
                    *extra,
                    *(["--dry-run"] if dry else []),
                ]
            )
            single.assert_not_called()
            batch.assert_not_called()
            return code, output

    def test_dry_run_counts_full_text_and_two_questions_per_partner(self):
        with (
            mock.patch.object(jj, "open_run_log") as log,
            mock.patch.object(jj.decidr_client, "remote_preflight") as consent,
        ):
            code, out = self.cli("--against", B, "--against", D, "--against", N)
        self.assertEqual(code, 0, out)
        self.assertEqual((out["data"]["pairs"], out["data"]["requests"]), (3, 1))
        body = out["data"]["request_bodies"][0]
        self.assertEqual(set(body["state"]), {"a"})
        self.assertIn(
            "Definitions: completed includes failures.", body["state"]["a"]["text"]
        )
        self.assertIn(
            "- The CLI MUST write every completed request.", body["state"]["a"]["text"]
        )
        self.assertEqual(len(body["questions"]), 6)
        for name in ("restates", "relation"):
            instructions = body["questions"]["b1_" + name]["instructions"]
            self.assertIn(B, instructions)
            self.assertIn("Definitions: log means append a row.", instructions)
            self.assertIn("- The CLI MUST NOT log a failure.", instructions)
        log.assert_not_called()
        consent.assert_not_called()

    def test_split_keeps_source_statement_indices_and_adrs_whole(self):
        code, out = self.cli("--against-all", "--split")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["data"]["pairs"], 6)
        questions = out["data"]["request_bodies"][0]["questions"]
        self.assertIn(B + ".s1", questions["b1_restates"]["instructions"])
        for i in range(1, 5):
            self.assertIn(B + f".s{i}", questions[f"b{i}_restates"]["instructions"])
        self.assertIn("Record B (" + D + ")", questions["b6_restates"]["instructions"])
        self.assertIn("Logs SHOULD be short", questions["b2_restates"]["instructions"])
        self.assertIn("The CLI MAY rotate", questions["b4_restates"]["instructions"])

    def test_authoring_review_selects_full_req_nfr_adr_corpus(self):
        index = json.loads(
            (Path(__file__).parent / "fixtures/record-review/index.json").read_text(
                encoding="utf-8"
            )
        )
        self.index = write(self.root, "review-index.json", index)
        candidate = "REQ-REVIEW-0001"
        with mock.patch.object(jj.decidr_client, "call_batch_results") as calls:
            code, out = run_cli(
                [
                    "crosscheck",
                    "--req",
                    candidate,
                    "--index",
                    self.index,
                    "--against-all",
                    "--split",
                    "--dry-run",
                ]
            )
        calls.assert_not_called()
        self.assertEqual(code, 0, out)
        self.assertEqual(out["data"]["pairs"], 5)
        compared = [
            question["instructions"]
            for body in out["data"]["request_bodies"]
            for key, question in body["questions"].items()
            if key.endswith("_restates")
        ]
        self.assertEqual(len(compared), 5)
        for record in index["requirements"] + index["decisions"]:
            if record["id"] == candidate:
                continue
            with self.subTest(record=record["id"]):
                self.assertEqual(sum(record["id"] in text for text in compared), 1)
        joined = "\n".join(compared)
        self.assertIn("MUST append each invocation to audit.jsonl.", joined)
        self.assertIn("MUST NOT append any invocation to audit.jsonl.", joined)
        self.assertIn("within 2 seconds", joined)
        self.assertIn("append-only JSON Lines", joined)

    def test_explicit_statement_and_split_duplicates(self):
        code, out = self.cli("--against", B + ".s3", "--against", B, "--split")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["data"]["pairs"], 4)
        self.assertIn(
            B + ".s3",
            out["data"]["request_bodies"][0]["questions"]["b1_restates"][
                "instructions"
            ],
        )
        for number in (2, 4):
            code, out = self.cli("--against", B + f".s{number}")
            self.assertEqual(code, 0, out)
            self.assertEqual(out["data"]["pairs"], 1)
        for selector in (B + ".s9", D + ".s1"):
            with self.subTest(selector=selector):
                code, out = self.cli("--against", selector)
                self.assertEqual((code, out["error"]["code"]), (2, "RECORD.STATEMENTS"))

    def test_count_and_byte_limits_pack_without_truncation(self):
        code, out = self.cli("--against-all", "--per-request", "2")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["data"]["requests"], 2)
        template = jj.crosscheck_questions(self.template, "fixture").value
        a = {"id": A, "text": "A"}
        partners = [
            jj.CrosscheckPartner(B, "漢" * 20),
            jj.CrosscheckPartner(N, "N" * 20),
        ]
        cap = max(
            len(json.dumps(jj.crosscheck_request(a, [p], template)).encode())
            for p in partners
        )
        packed = jj.crosscheck_packs(a, partners, template, 8, cap)
        self.assertEqual(packed, jj.Ok([[partners[0]], [partners[1]]]))
        exact = len(
            json.dumps(jj.crosscheck_request(a, partners[:1], template)).encode()
        )
        self.assertIsInstance(
            jj.crosscheck_packs(a, partners[:1], template, 8, exact), jj.Ok
        )
        self.assertIsInstance(
            jj.crosscheck_packs(a, partners[:1], template, 8, exact - 1), jj.Err
        )

    def test_oversize_or_invalid_input_is_refused_before_send(self):
        code, out = self.cli("--against", B, "--max-request-bytes", "100")
        self.assertEqual((code, out["error"]["code"]), (2, "JEV.CONTEXT_EXCEEDED"))
        self.assertIn(B, out["error"]["message"])
        for args in (("--per-request", "0"), ("--max-request-bytes", "0")):
            code, out = self.cli("--against", B, *args)
            self.assertEqual((code, out["error"]["code"]), (2, "VALIDATION.INPUT"))
        index = copy.deepcopy(INDEX)
        index["diagnostics"]["issues"] = [{"id": B, "rule": "CONTROLLED"}]
        self.index = write(self.root, "blocked.json", index)
        code, out = self.cli("--against", B)
        self.assertEqual((code, out["error"]["code"]), (2, "RECORD.DIAGNOSTICS"))

    def test_fixture_entries_use_probabilities_without_a_class_or_threshold(self):
        code, dry = self.cli("--against", B, "--split")
        self.assertEqual(code, 0)
        fixture = write(
            self.root,
            "answers.json",
            {"*": answer_maps(dry["data"]["request_bodies"][0]["questions"])},
        )
        with mock.patch.object(
            jj, "log_result_line", wraps=jj.log_result_line
        ) as logged:
            code, out = self.cli(
                "--against", B, "--split", "--answers-file", fixture, dry=False
            )
        self.assertEqual(code, 0, out)
        self.assertEqual(out["data"]["model"], "fixture")
        self.assertEqual(
            [e["statement_index"] for e in out["data"]["entries"]], [1, 2, 3, 4]
        )
        self.assertEqual(
            logged.call_args.args[1]["threshold"], jj.quality_settings(False).threshold
        )
        self.assertIsNone(logged.call_args.args[1]["verdict"])
        for entry in out["data"]["entries"]:
            self.assertEqual(
                set(entry),
                {
                    "item",
                    "partner",
                    "statement_index",
                    "statement",
                    "overlap_p",
                    "relation",
                },
            )
            self.assertEqual(
                (entry["item"], entry["partner"], entry["overlap_p"]), (A, B, 0.25)
            )
            self.assertEqual(entry["relation"]["A restricts B"], 0.4)
            self.assertEqual(set(entry["relation"]), set(jj.CROSSCHECK_RELATIONS))
            self.assertNotIn("Its record defines", entry["statement"])

    def test_success_and_refusal_log_lines_match_the_declared_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema is not installed")
        schema = json.loads(
            (SKILL / "assets/schemas/jev-batch-result.schema.json").read_text(
                encoding="utf-8"
            )
        )
        validator = jsonschema.Draft202012Validator(schema)
        for refused in (False, True):

            def transport(body, **kwargs):
                self.assertEqual(body["model"], jj.DEFAULT_MODEL)
                if refused:
                    return {
                        "ok": False,
                        "error": jj.ClientError("DECIDR.CONFIG", "controlled refusal"),
                    }
                return {
                    "ok": True,
                    "value": typed_answers(answer_maps(body["questions"])),
                    "model_answered": "controlled-model",
                    "attempts": 1,
                }

            with (
                self.subTest(refused=refused),
                mock.patch.object(
                    jj.decidr_client, "call_result", side_effect=transport
                ),
                mock.patch.object(
                    jj.decidr_client,
                    "remote_preflight",
                    return_value={"ok": True, "value": None},
                ),
                mock.patch.object(
                    jj, "log_result_line", wraps=jj.log_result_line
                ) as logged,
            ):
                code, out = run_cli(
                    ["crosscheck", "--req", A, "--against", B, "--index", self.index]
                )
            self.assertEqual(code, 2 if refused else 0, out)
            logged.assert_called_once()
            validator.validate(jj.decidr_client.json_answers(logged.call_args.args[1]))

    def test_against_all_split_reports_empty_records_without_aborting(self):
        index = copy.deepcopy(INDEX)
        empty = "REQ-T-0003"
        index["requirements"].append(requirement(empty))
        self.index = write(self.root, "empty.json", index)
        code, out = self.cli("--against-all", "--split")
        self.assertEqual(code, 0, out)
        self.assertEqual((out["data"]["pairs"], out["data"]["skipped"]), (6, [empty]))
        code, out = self.cli("--against", empty, "--split")
        self.assertEqual((code, out["error"]["code"]), (2, "RECORD.STATEMENTS"))

    def test_statement_questions_carry_their_own_records_definitions(self):
        for flags in (("--against", B + ".s2"), ("--against", B, "--split")):
            code, out = self.cli(*flags)
            self.assertEqual(code, 0, out)
            for question in out["data"]["request_bodies"][0]["questions"].values():
                self.assertIn(
                    "Its record defines: Definitions: log means append a row.",
                    question["instructions"],
                )
                self.assertNotIn(
                    "completed includes failures", question["instructions"]
                )
        code, out = self.cli("--against", B)
        self.assertEqual(code, 0, out)
        self.assertEqual(
            out["data"]["request_bodies"][0]["questions"]["b1_restates"][
                "instructions"
            ].count("Definitions: log means"),
            1,
        )

    def test_ctrl_c_during_send_exits_130_and_stops_later_packs(self):
        for translated in (False, True):
            error = jj.ClientError(
                "CANCELED", "interrupted", data={"id": "decision.cancelled"}
            )
            options = (
                {"return_value": {"ok": False, "error": error}}
                if translated
                else {"side_effect": KeyboardInterrupt}
            )
            with (
                self.subTest(translated=translated),
                mock.patch.object(jj.decidr_client, "call_result", **options) as call,
                mock.patch.object(
                    jj.decidr_client,
                    "remote_preflight",
                    return_value={"ok": True, "value": None},
                ),
            ):
                code, out = run_cli(
                    [
                        "crosscheck",
                        "--req",
                        A,
                        "--against-all",
                        "--per-request",
                        "1",
                        "--index",
                        self.index,
                    ]
                )
            self.assertEqual(code, 130, out)
            self.assertTrue(out["canceled"])
            self.assertEqual(out["error"]["code"], "CANCELED")
            call.assert_called_once()

    def test_override_is_used_by_live_client_and_whole_entries_have_null_statement(
        self,
    ):
        override = copy.deepcopy(self.template)
        override["questions"]["relation"]["instructions"] = (
            "OVERRIDE {id}: {text}. How do A and B relate?"
        )
        path = write(self.root, "override.json", override)

        def transport(body, **kwargs):
            self.assertEqual(kwargs["project"], "chosen")
            self.assertEqual(set(body["state"]), {"a"})
            self.assertTrue(
                body["questions"]["b1_relation"]["instructions"].startswith(
                    "OVERRIDE " + B
                )
            )
            return {
                "ok": True,
                "value": typed_answers(answer_maps(body["questions"])),
                "model_answered": "controlled-model",
                "attempts": 1,
            }

        with (
            mock.patch.object(
                jj.decidr_client, "call_result", side_effect=transport
            ) as call,
            mock.patch.object(
                jj.decidr_client,
                "remote_preflight",
                return_value={"ok": True, "value": None},
            ),
        ):
            code, out = run_cli(
                [
                    "crosscheck",
                    "--req",
                    A,
                    "--against",
                    B,
                    "--index",
                    self.index,
                    "--questions",
                    path,
                    "--project",
                    "chosen",
                ]
            )
        self.assertEqual(code, 0, out)
        call.assert_called_once()
        entry = out["data"]["entries"][0]
        self.assertIsNone(entry["statement_index"])
        self.assertIsNone(entry["statement"])
        self.assertEqual(out["data"]["model"], "controlled-model")

    def test_missing_project_stops_after_one_refused_pack(self):
        refused = jj.ClientError(
            "DECIDR.CONFIG",
            "upstream project missing",
            data={"id": "config.missing_project"},
        )
        with (
            mock.patch.object(
                jj.decidr_client,
                "call_result",
                return_value={"ok": False, "error": refused},
            ) as call,
            mock.patch.object(
                jj.decidr_client,
                "remote_preflight",
                return_value={"ok": True, "value": None},
            ),
        ):
            code, out = run_cli(
                [
                    "crosscheck",
                    "--req",
                    A,
                    "--against-all",
                    "--per-request",
                    "1",
                    "--index",
                    self.index,
                ]
            )
        self.assertEqual((code, out["error"]["code"]), (2, "DECIDR.CONFIG"))
        call.assert_called_once()
        self.assertIsNone(call.call_args.kwargs["project"])
        for field in ("message", "suggested_action"):
            self.assertIn("--project", out["error"][field])
            self.assertIn("SC_PROJECT", out["error"][field])

    def test_template_validation_and_no_brace_substitution_inside_record_text(self):
        template = jj.crosscheck_questions(self.template, "fixture").value
        partner = jj.CrosscheckPartner(B, "A literal {id} and {text} stay intact.")
        body = jj.crosscheck_request({"id": A, "text": "A"}, [partner], template)
        self.assertIn(partner.text, body["questions"]["b1_restates"]["instructions"])
        invalid = copy.deepcopy(self.template)
        invalid["questions"]["relation"]["criteria"].pop("unrelated")
        self.assertIsInstance(jj.crosscheck_questions(invalid, "bad"), jj.Err)
        with mock.patch.object(jj.decidr_client, "call_result") as call:
            code, out = run_cli(
                [
                    "doctor",
                    str(SKILL / "assets/questions/crosscheck.json"),
                    "--repository-root",
                    str(self.root),
                ]
            )
        self.assertEqual(code, 0, out)
        call.assert_not_called()

    def test_against_all_with_no_other_records_sends_nothing(self):
        index = copy.deepcopy(INDEX)
        index["requirements"] = index["requirements"][:1]
        index["decisions"] = []
        self.index = write(self.root, "only-a.json", index)
        code, out = self.cli("--against-all", dry=False)
        self.assertEqual(code, 0, out)
        self.assertEqual(
            (out["data"]["pairs"], out["data"]["requests"], out["data"]["entries"]),
            (0, 0, []),
        )


if __name__ == "__main__":
    unittest.main()
