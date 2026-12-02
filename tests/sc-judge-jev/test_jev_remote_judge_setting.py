"""The committed allow_remote_judge answer gates every live Jev call; judge_jev_settings.py records it.

Ported from plan-anchor's tests/sc-plan-anchor/test_remote_judge_setting.py (LiveCallConsentTests,
SetCommandTests), run through `batch`. Each repository is a scratch directory with a ``.git`` marker;
the transport is stubbed, so nothing leaves the machine.
"""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from child_support import run_child
from jev_support import SCRIPTS
from test_jev_judge import (
    BatchTransport,
    env,
    jj,
    jsonl,
    plan_answers,
    request_line,
    run_cli,
    write,
)  # noqa: F401
import judge_jev_settings as settings_mod  # noqa: E402

SETTINGS_SCRIPT = SCRIPTS / "judge_jev_settings.py"
HAS_YAML = importlib.util.find_spec("yaml") is not None
NO_YAML = "PyYAML is not installed (python3 -m pip install pyyaml); parsing a present settings file needs it"
KEY = {"TYPESAFE_API_KEY": "sk-test-0001"}
HEADER = (
    "# .sc/judge-jev/settings.yaml\n"
    "# Repository settings for the sc-judge-jev plugin; commit this file, never put secrets in it.\n"
    "schema_version: 1\n"
)
REMOTE_COMMENT = "# allow_remote_judge: may record text be sent to TypeSafe (Jev) for judging? Only the user decides it.\n"
ABSENT_ACTION = (
    "Ask the user once whether this text may be sent to TypeSafe (Jev), record the answer with "
    "`python3 scripts/judge_jev_settings.py set allow_remote_judge true|false`, and commit "
    ".sc/judge-jev/settings.yaml. Never infer consent from prior runs. "
    "Use --dry-run to inspect the request instead."
)
WHAT = "The anchor statements, scopes and item texts in the request stream"


class Repo:
    """A repository root (``.git`` marker) with an optional settings file."""

    def __init__(self, test, text=None):
        td = tempfile.TemporaryDirectory()
        test.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        (self.root / ".git").mkdir()
        if text is not None:
            self.write(text)

    @property
    def settings(self):
        return self.root / ".sc" / "judge-jev" / "settings.yaml"

    def write(self, text):
        self.settings.parent.mkdir(parents=True, exist_ok=True)
        self.settings.write_text(text, encoding="utf-8")

    def answer(self, value):
        self.write(f"schema_version: 1\nallow_remote_judge: {value}\n")
        return self


class Batched:
    """`batch` over one request line with a stubbed transport and the real consent lookup (no consent mock)."""

    def __init__(self, test, repo, env_values=None, transport=None, extra=()):
        self.transport = transport if transport is not None else BatchTransport()
        d = tempfile.mkdtemp(dir=str(repo.root))
        src = write(d, "in.jsonl", jsonl([request_line()]))
        err = io.StringIO()
        argv = ["batch", "--input", src, "--repository-root", str(repo.root), *extra]
        with (
            env(**(dict(KEY) if env_values is None else env_values)),
            mock.patch.object(
                jj.decidr_client, "call_batch_results", side_effect=self.transport
            ) as call,
            contextlib.redirect_stderr(err),
        ):
            self.code, self.out = run_cli(argv)
        test.assertEqual(
            err.getvalue(), ""
        )  # every case here either answers or fails before the first line
        if call.called:
            selected = [
                value
                for flag, value in zip(argv, argv[1:])
                if flag == "--repository-root"
            ][-1]
            test.assertEqual(call.call_args.kwargs["repository_root"], selected)


def yaml_test(fn):
    return unittest.skipUnless(HAS_YAML, NO_YAML)(fn)


class LiveCallConsentTests(unittest.TestCase):
    @yaml_test
    def test_true_lets_the_call_through(self):
        b = Batched(self, Repo(self).answer("true"))
        self.assertEqual(
            (b.code, b.out["verdict"], len(b.transport.bodies)), (0, "satisfied", 1)
        )

    @yaml_test
    def test_true_is_found_from_a_subdirectory(self):
        repo = Repo(self).answer("true")
        sub = repo.root / "doc" / "plan"
        sub.mkdir(parents=True)
        with mock.patch.object(settings_mod, "_git_toplevel", lambda start: None):
            self.assertTrue(
                settings_mod.remote_judge_consent(
                    settings_mod.find_repo_root(sub).value
                ).value
            )
        b = Batched(
            self, repo, extra=["--repository-root", str(sub)]
        )  # the later flag wins
        self.assertEqual((b.code, len(b.transport.bodies)), (0, 1))

    @yaml_test
    def test_false_is_refused(self):
        b = Batched(self, Repo(self).answer("false"))
        self.assertEqual(
            (b.code, b.out["error"]["code"], b.transport.bodies),
            (2, "POLICY.REMOTE_JUDGE_DISABLED", []),
        )
        self.assertIn("sets allow_remote_judge: false", b.out["error"]["message"])
        self.assertIn(
            "only the user changes this setting", b.out["error"]["suggested_action"]
        )

    def test_absent_file_is_refused_with_the_ask_once_action(self):
        b = Batched(self, Repo(self))
        self.assertEqual(b.code, 2)
        self.assertEqual(
            b.out,
            {
                "success": False,
                "data": None,
                "error": {
                    "code": "POLICY.REMOTE_JUDGE_DISABLED",
                    "message": f"Sending text to TypeSafe is disabled. {WHAT} would leave this "
                    "machine. .sc/judge-jev/settings.yaml does not set allow_remote_judge.",
                    "recoverable": False,
                    "suggested_action": ABSENT_ACTION,
                },
            },
        )
        self.assertEqual(b.transport.bodies, [])

    def test_absent_answer_needs_no_pyyaml(self):
        with mock.patch.dict(sys.modules, {"yaml": None}):
            b = Batched(self, Repo(self))
        self.assertEqual(
            (b.code, b.out["error"]["code"], b.transport.bodies),
            (2, "POLICY.REMOTE_JUDGE_DISABLED", []),
        )

    @yaml_test
    def test_file_without_the_key_is_refused_as_absent(self):
        b = Batched(self, Repo(self, "schema_version: 1\n"))
        self.assertEqual(
            (b.code, b.out["error"]["suggested_action"], b.transport.bodies),
            (2, ABSENT_ACTION, []),
        )

    @yaml_test
    def test_malformed_consent_is_refused_before_client_is_called(self):
        b = Batched(self, Repo(self, "schema_version: [1\n"), env_values={})
        self.assertEqual(
            (b.code, b.out["error"]["code"], b.transport.bodies),
            (2, "SETTINGS.MALFORMED", []),
        )

    def test_old_flag_is_a_usage_error(self):
        b = Batched(self, Repo(self), extra=["--allow-remote"])
        self.assertEqual(
            (b.code, b.out["success"], b.out["error"]["code"]),
            (2, False, "VALIDATION.INPUT"),
        )
        self.assertIn(
            "unrecognized arguments: --allow-remote", b.out["error"]["message"]
        )
        self.assertEqual(b.transport.bodies, [])

    @yaml_test
    def test_invalid_value_is_a_typed_error(self):
        for value in ("'true'", "1", "null", "maybe", "[true]"):
            with self.subTest(value=value):
                b = Batched(self, Repo(self).answer(value))
                self.assertEqual(
                    (b.code, b.out["error"]["code"], b.transport.bodies),
                    (2, "SETTINGS.INVALID_REMOTE_JUDGE", []),
                )

    @yaml_test
    def test_yaml_yes_lets_the_call_through(self):
        """Operator decision 2026-10-19 (plan-anchor): YAML 1.1 ``yes`` is a bool and counts as true."""
        repo = Repo(self).answer("yes")
        self.assertIs(settings_mod.remote_judge_consent(repo.root).value, True)
        b = Batched(self, repo)
        self.assertEqual(
            (b.code, b.out["verdict"], len(b.transport.bodies)), (0, "satisfied", 1)
        )

    @yaml_test
    def test_yaml_no_is_refused(self):
        repo = Repo(self).answer("no")
        self.assertIs(settings_mod.remote_judge_consent(repo.root).value, False)
        b = Batched(self, repo)
        self.assertEqual(
            (b.code, b.out["error"]["code"], b.transport.bodies),
            (2, "POLICY.REMOTE_JUDGE_DISABLED", []),
        )

    @yaml_test
    def test_quoted_yes_and_no_are_strings_not_answers(self):
        for value in ("'yes'", '"yes"', "'no'", '"no"'):
            with self.subTest(value=value):
                b = Batched(self, Repo(self).answer(value))
                self.assertEqual(
                    (b.code, b.out["error"]["code"], b.transport.bodies),
                    (2, "SETTINGS.INVALID_REMOTE_JUDGE", []),
                )

    @yaml_test
    def test_unknown_key_is_still_rejected(self):
        for text in (
            "schema_version: 1\nallow_remote_judge: true\nallow_remote: true\n",
            "schema_version: 1\nallow_remote_judge: true\nanchor_tracker: br\n",
            "schema_version: 1\nallow_remote_judge: true\nplan_dir: docs/plans/phase-a\n",
        ):
            with self.subTest(text=text):
                b = Batched(self, Repo(self, text))
                self.assertEqual(
                    (b.code, b.out["error"]["code"], b.transport.bodies),
                    (2, "SETTINGS.UNKNOWN_KEY", []),
                )

    def test_missing_pyyaml_with_a_settings_file_is_dependency_error(self):
        with mock.patch.dict(sys.modules, {"yaml": None}):
            b = Batched(
                self, Repo(self, "schema_version: 1\nallow_remote_judge: true\n")
            )
        self.assertEqual(
            (b.code, b.out["error"]["code"], b.transport.bodies),
            (2, "DEPENDENCY.PYYAML", []),
        )
        self.assertIn(
            "python3 -m pip install pyyaml", b.out["error"]["suggested_action"]
        )

    def test_outside_a_repository_is_a_typed_error(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(settings_mod, "_git_toplevel", lambda start: None):
                outcome = settings_mod.find_repo_root(Path(d))
            if outcome.ok:
                self.skipTest("the temporary directory is inside a repository here")
            t = BatchTransport()
            src = write(d, "in.jsonl", jsonl([request_line()]))
            with (
                env(**KEY),
                mock.patch.object(jj.decidr_client, "call_batch_results", t),
                mock.patch.object(settings_mod, "_git_toplevel", lambda start: None),
            ):
                code, out = run_cli(["batch", "--input", src, "--repository-root", d])
            self.assertEqual(
                (code, out["error"]["code"], t.bodies), (2, "REPO.NOT_FOUND", [])
            )

    def test_dry_run_and_fixture_answers_need_no_setting(self):
        with (
            tempfile.TemporaryDirectory() as d
        ):  # not a repository, no settings, no key
            fixture = write(d, "answers.json", {"*": plan_answers()})
            src = write(d, "in.jsonl", jsonl([request_line()]))
            missing = str(Path(d) / "no-such-dir")
            for extra in (["--dry-run"], ["--answers-file", fixture]):
                with self.subTest(extra=extra):
                    t = BatchTransport()
                    with (
                        env(),
                        mock.patch.object(jj.decidr_client, "call_batch_results", t),
                        mock.patch.dict(sys.modules, {"yaml": None}),
                    ):
                        code, out = run_cli(
                            [
                                "batch",
                                "--input",
                                src,
                                *extra,
                                "--repository-root",
                                missing,
                            ]
                        )
                    self.assertEqual((code, t.bodies), (0, []), out)


@unittest.skipUnless(HAS_YAML, NO_YAML)
class SetCommandTests(unittest.TestCase):
    def main(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = settings_mod.main(list(argv))
        return code, json.loads(buf.getvalue())

    def test_set_true_writes_the_committed_form_and_reads_back(self):
        repo = Repo(self)
        code, out = self.main(
            "set", "allow_remote_judge", "true", "--repository-root", str(repo.root)
        )
        self.assertEqual(code, 0, out)
        self.assertEqual(
            (
                out["data"]["value"],
                out["data"]["previous"],
                out["data"]["written"],
                out["data"]["commit_paths"],
            ),
            (True, None, True, [".sc/judge-jev/settings.yaml"]),
        )
        self.assertEqual(
            repo.settings.read_text(encoding="utf-8"),
            HEADER + REMOTE_COMMENT + "allow_remote_judge: true\n",
        )
        code, out = self.main("show", "--repository-root", str(repo.root))
        self.assertEqual(
            (code, out["data"]["allow_remote_judge"], out["data"]["settings_present"]),
            (0, True, True),
        )
        self.assertEqual(
            sorted(out["data"]),
            [
                "allow_remote_judge",
                "reports_dir",
                "repository_root",
                "schema_version",
                "settings_inherited",
                "settings_path",
                "settings_present",
                "settings_relpath",
            ],
        )
        self.assertTrue(settings_mod.remote_judge_consent(repo.root).value)

    def test_set_false_reports_the_change_and_a_repeat_writes_nothing(self):
        repo = Repo(self)
        self.main(
            "set", "allow_remote_judge", "true", "--repository-root", str(repo.root)
        )
        code, out = self.main(
            "set", "allow_remote_judge", "false", "--repository-root", str(repo.root)
        )
        self.assertEqual(
            (
                code,
                out["data"]["previous"],
                out["data"]["value"],
                out["data"]["written"],
            ),
            (0, True, False, True),
        )
        self.assertEqual(
            repo.settings.read_text(encoding="utf-8"),
            HEADER + REMOTE_COMMENT + "allow_remote_judge: false\n",
        )
        code, out = self.main(
            "set", "allow_remote_judge", "false", "--repository-root", str(repo.root)
        )
        self.assertEqual(
            (code, out["data"]["written"], out["data"]["commit_paths"]), (0, False, [])
        )

    def test_bad_arguments_are_validation_input(self):
        repo = Repo(self)
        for argv in (
            ["set", "allow_remote_judge", "yes"],
            ["set", "allow_remote_judge", "True"],
            ["set", "anchor_tracker", "br"],
            ["set", "plan_dir", "docs/plans/phase-a"],
            ["set", "allow_remote_judge"],
            ["delete"],
        ):
            with self.subTest(argv=argv):
                code, out = self.main(*argv, "--repository-root", str(repo.root))
                self.assertEqual((code, out["error"]["code"]), (2, "VALIDATION.INPUT"))
        self.assertFalse(repo.settings.exists())

    def test_a_malformed_file_is_never_overwritten(self):
        for text, code_expected in (
            ("schema_version: [1\n", "SETTINGS.MALFORMED"),
            ("schema_version: 1\nfast: 1\n", "SETTINGS.UNKNOWN_KEY"),
            ("schema_version: 2\n", "SETTINGS.SCHEMA_VERSION"),
            (
                "schema_version: 1\nallow_remote_judge: 'no'\n",
                "SETTINGS.INVALID_REMOTE_JUDGE",
            ),
        ):
            with self.subTest(text=text):
                repo = Repo(self, text)
                code, out = self.main(
                    "set",
                    "allow_remote_judge",
                    "true",
                    "--repository-root",
                    str(repo.root),
                )
                self.assertEqual((code, out["error"]["code"]), (2, code_expected))
                self.assertEqual(repo.settings.read_text(encoding="utf-8"), text)

    def test_set_over_a_yaml_yes_writes_false_and_keeps_yes_as_true(self):
        repo = Repo(self, HEADER + "allow_remote_judge: yes\n")
        code, out = self.main(
            "set", "allow_remote_judge", "true", "--repository-root", str(repo.root)
        )
        self.assertEqual(
            (code, out["data"]["previous"], out["data"]["written"]), (0, True, False)
        )  # already true
        code, out = self.main(
            "set", "allow_remote_judge", "false", "--repository-root", str(repo.root)
        )
        self.assertEqual(
            (
                code,
                out["data"]["previous"],
                out["data"]["value"],
                out["data"]["written"],
            ),
            (0, True, False, True),
        )
        self.assertEqual(
            repo.settings.read_text(encoding="utf-8"),
            HEADER + REMOTE_COMMENT + "allow_remote_judge: false\n",
        )

    def test_missing_pyyaml_is_a_typed_error(self):
        repo = Repo(self)
        with mock.patch.dict(sys.modules, {"yaml": None}):
            code, out = self.main(
                "set", "allow_remote_judge", "true", "--repository-root", str(repo.root)
            )
        self.assertEqual((code, out["error"]["code"]), (2, "DEPENDENCY.PYYAML"))
        self.assertFalse(repo.settings.exists())

    def test_the_script_runs_end_to_end(self):
        repo = Repo(self)
        run_child(["git", "init", "-q", str(repo.root)], check=True)
        proc = run_child(
            [
                sys.executable,
                str(SETTINGS_SCRIPT),
                "set",
                "allow_remote_judge",
                "true",
                "--repository-root",
                str(repo.root),
            ],
            text=True,
            encoding="utf-8",
            env={k: v for k, v in os.environ.items() if k != "TYPESAFE_API_KEY"},
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(json.loads(proc.stdout)["data"]["written"])
        self.assertIn(
            "allow_remote_judge: true\n", repo.settings.read_text(encoding="utf-8")
        )

    def test_schema_version_stays_one(self):
        self.assertEqual(settings_mod.SCHEMA_VERSION, 1)
        self.assertEqual(
            settings_mod.ALLOWED_KEYS,
            ("schema_version", "allow_remote_judge", "reports_dir"),
        )
        self.assertEqual(settings_mod.SETTINGS_RELPATH, ".sc/judge-jev/settings.yaml")


if __name__ == "__main__":
    unittest.main()
