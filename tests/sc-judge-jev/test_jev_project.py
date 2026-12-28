"""Project forwarding and upstream refusal handling; controlled clients, no live calls."""

import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from jev_support import Loopback, isolated_test_environment
from jev_support import compose_jobs

import jev_judge as jj
from test_definitions import ADR, definition, iri, ttl
from test_jev_judge import plan_answers, request_line, run_cli, write
from test_quality import INDEX


class ProjectTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        environment = {
            "HOME": str(self.root),
            "USERPROFILE": str(self.root),
            "SC_AGENT_HOME": str(self.root / "sc-agent"),
            "PATH": os.environ.get("PATH", ""),
        }
        patcher = mock.patch.dict(
            os.environ, isolated_test_environment(environment), clear=True
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        previous = Path.cwd()
        os.chdir(self.root)
        self.addCleanup(os.chdir, previous)
        index = write(self.root, "index.json", INDEX)
        stream = write(self.root, "requests.jsonl", json.dumps(request_line()) + "\n")
        definitions = write(
            self.root,
            "terms.ttl",
            ttl(definition("fast", "fast", "Under 5 s.", "docs/r.md", (ADR, None))),
        )
        self.commands = [
            ["quality", "--index", index, "--adr", "ADR-T-0001"],
            ["batch", "--input", stream],
            [
                "drift",
                "--old-index",
                index,
                "--new-index",
                index,
                "--adr",
                "ADR-T-0001",
                "--controls",
                "0",
                "--question-set",
                "brief",
            ],
            [
                "compare-definition",
                "--index",
                index,
                "--adr",
                "ADR-T-0001",
                "--definitions",
                definitions,
                "--definition",
                iri("fast"),
            ],
        ]

    @staticmethod
    def answers(questions):
        return {
            qid: {
                "type": "choice",
                "choice": next(iter(q["criteria"])),
                "confidence": 1.0,
                "probabilities": {
                    choice: float(i == 0) for i, choice in enumerate(q["criteria"])
                },
            }
            for qid, q in questions.items()
        }

    def test_every_live_command_help_lists_project(self):
        for command in self.commands:
            with (
                self.subTest(command=command[0]),
                contextlib.redirect_stdout(io.StringIO()) as output,
            ):
                with self.assertRaises(SystemExit) as stopped:
                    jj.main([command[0], "--help"])
                self.assertEqual(stopped.exception.code, 0)
                self.assertIn("--project", output.getvalue())

    def test_the_named_project_or_that_of_the_environment_is_on_the_run_and_its_lines(
        self,
    ):
        for extra, expected in (
            (["--project", "chosen"], "chosen"),
            ([], "upstream-environment"),
            (["--project", ""], "upstream-environment"),
        ):
            for command in self.commands:
                with (
                    self.subTest(extra=extra, command=command[0]),
                    Loopback(
                        lambda body: self.answers(body["questions"]),
                        project="upstream-environment",
                    ) as live,
                ):
                    code, output = run_cli([*command, *extra])
                    self.assertEqual(code, 0, output)
                    self.assertEqual(
                        self.identities(live), [(self.root.name, expected)]
                    )
                    if command[0] == "batch":
                        self.assertEqual(output["project"], expected)

    @staticmethod
    def identities(live):
        rows = live.rows("SELECT repo, project FROM result_runs ORDER BY rowid")
        return [(repo.rpartition("/")[2], project) for repo, project in rows]

    def test_a_cached_answer_keeps_the_project_of_the_run_that_uses_it(self):
        reply = lambda body: self.answers(body["questions"])  # noqa: E731
        with Loopback(reply) as live:
            for project in ("first", "second"):
                code, output = run_cli([*self.commands[1], "--project", project])
                self.assertEqual((code, output["project"]), (0, project))
            self.assertEqual(len(live.bodies), 1)
            self.assertEqual(
                self.identities(live),
                [(self.root.name, "first"), (self.root.name, "second")],
            )

    def test_the_run_records_the_repository_that_repository_root_names(self):
        other = self.root / "other"
        other.mkdir()
        for command in self.commands:
            for root, name in ((str(other), "other"), ("", self.root.name)):
                with (
                    self.subTest(command=command[0], root=root),
                    Loopback(lambda body: self.answers(body["questions"])) as live,
                ):
                    code, output = run_cli([*command, "--repository-root", root])
                    self.assertEqual(code, 0, output)
                    self.assertEqual(self.identities(live), [(name, "fixture-project")])

    def test_the_project_of_the_configuration_is_on_the_line(self):
        reply = lambda body: self.answers(body["questions"])  # noqa: E731
        with Loopback(reply, project=None) as live:
            path = live.home / "sc-agent.json"
            settings = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(
                json.dumps({**settings, "project": "configured"}), encoding="utf-8"
            )
            code, output = run_cli(self.commands[1])
            self.assertEqual((code, output["project"]), (0, "configured"))
            self.assertEqual(self.identities(live), [(self.root.name, "configured")])

    def test_a_configuration_error_of_a_request_does_not_stop_the_queue(self):
        """The wheel's records are controlled: its real configuration errors are refused when the Run opens."""
        error = {"id": "config.invalid", "category": "config", "message": "refused"}

        def send_batch(requests, *, on_result, cache):
            rows = []
            for index, _request in enumerate(requests):
                result = {"ok": False, "error": error}
                on_result(index, result)
                rows.append({"index": index, "result": result})
            return {"ok": True, "value": rows}

        run = mock.Mock(run_id={"ok": True, "value": "r"}, send_batch=send_batch)
        live = jj.Live(run, "r", {"repo": "r", "project": "p"}, None)
        lines = [request_line(str(i)) for i in range(3)]
        got = jj.judge_jobs(
            compose_jobs(lines, jj.quality_settings(False)),
            jj.quality_settings(False),
            None,
            live,
        )
        self.assertEqual(
            [outcome.line["error"]["code"] for outcome in got.value],
            ["DECIDR.CONFIG"] * 3,
        )
        run.cancel.assert_not_called()

    def test_a_configuration_error_of_the_run_is_refused_before_any_request(self):
        write(self.root, ".env", "no assignment\n")
        with Loopback(lambda _body: self.fail("sent")) as live:
            del os.environ["LOOPBACK_KEY"]  # so the key is looked up in .env
            code, output = run_cli(self.commands[1])
            self.assertEqual((code, output["error"]["code"]), (2, "DECIDR.CONFIG"))
            self.assertIn(".env", output["error"]["message"])
            self.assertEqual(self.identities(live), [])

    def test_a_missing_project_stops_every_command_before_any_request(self):
        commands = [list(command) for command in self.commands]
        commands[0] += [
            "--req",
            "REQ-T-0001",
        ]  # Multiple statements and a later record must not continue.
        commands[2] += ["--controls", "3"]
        queue = write(
            self.root,
            "queue.jsonl",
            "".join(json.dumps(request_line(str(i))) + "\n" for i in range(3)),
        )
        commands.append(["batch", "--input", queue])
        for command in commands:
            with (
                self.subTest(command=command),
                Loopback(lambda _body: {}, project=None) as live,
                mock.patch.object(
                    jj.decidr_client,
                    "call_batch_results",
                    wraps=jj.decidr_client.call_batch_results,
                ) as batch,
            ):
                # run_cli parses the entire stdout as one JSON value: a second
                # envelope or a queued result line would leave raw text.
                code, output = run_cli(command)
                self.assertIsInstance(output, dict)
                self.assertEqual((code, output["error"]["code"]), (2, "DECIDR.CONFIG"))
                for field in ("message", "suggested_action"):
                    self.assertIn("--project", output["error"][field])
                    self.assertIn("SC_PROJECT", output["error"][field])
                batch.assert_not_called()
                self.assertEqual(live.bodies, [])
                self.assertEqual(self.identities(live), [])

    def test_offline_commands_need_no_project(self):
        def questions(value):
            if isinstance(value, dict):
                candidate = value.get("questions")
                if isinstance(candidate, dict) and all(
                    "criteria" in q for q in candidate.values()
                ):
                    return candidate
                parts = value.values()
            elif isinstance(value, list):
                parts = value
            else:
                return None
            return next((found for part in parts if (found := questions(part))), None)

        for command in self.commands:
            with (
                self.subTest(command=command[0]),
                mock.patch.object(jj.decidr_client, "call_batch_results") as batch,
                mock.patch.object(jj.decidr_client, "call_result") as single,
            ):
                code, output = run_cli([*command, "--dry-run"])
                self.assertEqual(code, 0, output)
                answers = write(
                    self.root,
                    "answers.json",
                    # a dry-run line of batch does not hold its request
                    {
                        "*": plan_answers()
                        if command[0] == "batch"
                        else self.answers(questions(output))
                    },
                )
                code, output = run_cli([*command, "--answers-file", answers])
                self.assertEqual(code, 0, output)
                batch.assert_not_called()
                single.assert_not_called()


if __name__ == "__main__":
    unittest.main()
