"""Offline reporting: exact inputs, real strict renders, controlled failures and time."""

import contextlib
import copy
import datetime as dt
import hashlib
from html.parser import HTMLParser
import io
import importlib.util
import os
import re
import shutil
import sys
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import subprocess
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

from jev_support import SKILL, Loopback
import crosscheck_report as report
from result import Ok
from test_crosscheck import answer_maps
from test_jev_judge import run_cli
import judge_jev_settings as settings
import judge_jev_paths as paths

A, B, D = "REQ-T-0001", "REQ-T-0002", "ADR-T-0001"
NOW = dt.datetime(2026, 11, 28, 20, 30, 40, tzinfo=dt.timezone.utc)
HAS_YAML = importlib.util.find_spec("yaml") is not None
HAS_COMPOSE_WHEEL = importlib.util.find_spec("sc_compose") is not None

TEXT = 'The CLI MUST preserve <details> & "quotes" and </pre><script id="injected">x</script>.'
INDEX = {
    "metadata": {
        "repository": "urn:raptor:repo:test",
        "generated": "2026-11-28T20:00:00Z",
    },
    "requirements": [
        {
            "id": rid,
            "requirement_statement": {
                "text": "Definitions: CLI is the command line.",
                "statements": [{"text": text}],
            },
        }
        for rid, text in ((A, TEXT), (B, "The CLI MUST log requests."))
    ],
    "decisions": [{"id": D, "decision": {"text": "Use SQLite."}}],
}


def entry(a, b, overlap, restriction, index=1):
    return {
        "item": a,
        "partner": b,
        "statement_index": index,
        "statement": None
        if index is None
        else (TEXT if b == A else "The CLI MUST log requests."),
        "overlap_p": overlap,
        "relation": dict(
            zip(report.RELATIONS, (0.0, 1.0 - restriction, restriction, 0.0, 0.0))
        ),
    }


class Links(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.hrefs = []
        self.copies = []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.hrefs += [
            v for k, v in attrs if tag == "a" and k == "href" and not v.startswith("#")
        ]
        self.copies += [
            v for k, v in attrs if tag == "button" and k == "data-copy-text"
        ]


class CrosscheckReports(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.index = self.root / "index.json"
        self.input = self.root / "xc-test.json"
        self.document = {
            "success": True,
            "error": None,
            "data": {
                "dry_run": False,
                "requests": 2,
                "pairs": 4,
                "model": "real-model-name",
                "models": ["real-model-name"],
                "entries": [
                    entry(A, B, 0.9, 0.6),
                    entry(B, A, 0.95, 0.77),
                    entry(A, D, 0.2, 0.59, None),
                    entry(A, B, 0.9, 0.6),
                ],
            },
        }
        self.write()

    def write(self, index=None, document=None):
        self.index.write_text(
            json.dumps(index or INDEX, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        self.input.write_text(
            json.dumps(document or self.document, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def documents(self):
        """What ``stored`` gives for a run whose output is the written document."""
        raw = self.input.read_bytes()
        return [("run-1", json.loads(raw), raw)]

    def main(self, *flags):
        """The command on a stored run whose output is the written document."""
        output = io.StringIO()
        document = json.loads(self.input.read_text(encoding="utf-8"))
        with (
            mock.patch.object(
                report.jev_store, "crosscheck_result", return_value=Ok(document)
            ),
            contextlib.redirect_stdout(output),
        ):
            code = report.main(
                [
                    "run-1",
                    "--index",
                    str(self.index),
                    "--out",
                    str(self.root / "out"),
                    *flags,
                ]
            )
        return code, json.loads(output.getvalue())

    def args(self, *flags):
        return report.parser().parse_args(
            [
                "run-1",
                "--index",
                str(self.index),
                "--out",
                str(self.root / "out"),
                "--subject",
                "test",
                "--repository-root",
                str(self.root),
                *flags,
            ]
        )

    def test_cutoff_boundaries_sorting_and_directed_duplicates_are_preserved(self):
        model, _, restriction, overlap = report.prepare(
            self.args(), self.documents()
        ).value
        self.assertEqual(
            model["totals"],
            {
                "records": 3,
                "entries": 4,
                "requests": 2,
                "restriction_shown": 3,
                "overlap_shown": 3,
            },
        )
        self.assertEqual([e["ordinal"] for e in restriction], [2, 1, 4])
        self.assertEqual([e["ordinal"] for e in overlap], [2, 1, 4])
        self.assertEqual(
            [(e["item"], e["partner"]) for e in restriction], [(B, A), (A, B), (A, B)]
        )
        self.assertEqual(model["entries"][2]["b_text"], "Use SQLite.")
        self.assertEqual(model["inputs"][0]["result"], self.document)
        changed = report.prepare(
            self.args("--restriction-cutoff", ".8"), self.documents()
        ).value[0]
        self.assertEqual(changed["lists"]["restriction"], [])
        self.assertEqual(changed["lists"]["overlap"], model["lists"]["overlap"])

    def test_decision_text_comes_from_the_table_not_its_id_prefix(self):
        decision_id = "DEC-T-0001"
        index = copy.deepcopy(INDEX)
        index["decisions"][0]["id"] = decision_id
        document = copy.deepcopy(self.document)
        document["data"].update(
            pairs=2,
            entries=[
                entry(A, decision_id, 0.9, 0.6, None),
                entry(decision_id, A, 0.9, 0.6),
            ],
        )
        self.write(index=index, document=document)
        outcome = report.prepare(self.args(), self.documents())
        self.assertTrue(outcome.ok, getattr(outcome, "error", None))
        entries = outcome.value[0]["entries"]
        self.assertEqual(entries[0]["b_text"], "Use SQLite.")
        self.assertEqual(entries[1]["a_text"], "Use SQLite.")

    def test_decimal_restriction_sums_preserve_values_and_cutoff_boundaries(self):
        cases = (
            ((0.69, 0.02, 0.06), 0.77, 0.77, True),
            ((0.1, 0.2, 0), 0.3, 0.3, True),
            ((0.1, 0.2, 0.3), 0.6, 0.6, True),
            ((0.1, 0.2, 0.2999999999999), 0.5999999999999, 0.6, False),
            ((0.1, 0.2, 0.3000000000001), 0.6000000000001, 0.6, True),
        )
        for values, expected, cutoff, shown in cases:
            with self.subTest(values=values, cutoff=cutoff):
                document = copy.deepcopy(self.document)
                original = entry(A, B, 0.9, expected)
                original["relation"].update(zip(report.RESTRICTIONS, values))
                document["data"].update(pairs=1, entries=[original])
                self.write(document=document)
                model, _, restriction, _ = report.prepare(
                    self.args("--restriction-cutoff", str(cutoff)), self.documents()
                ).value
                enriched = model["entries"][0]
                self.assertEqual(enriched["restriction_sum"], expected)
                self.assertEqual(
                    json.loads(report.json_bytes(enriched))["restriction_sum"], expected
                )
                self.assertEqual({key: enriched[key] for key in original}, original)
                self.assertEqual(model["inputs"][0]["result"], document)
                self.assertEqual(
                    [e["ordinal"] for e in restriction], [1] if shown else []
                )

    def test_missing_statement_index_is_a_typed_input_error(self):
        document = copy.deepcopy(self.document)
        document["data"]["entries"][2].pop("statement_index")  # whole-record B
        self.write(document=document)
        code, out = self.main()
        self.assertEqual((code, out["error"]["code"]), (2, "REPORT.INPUT"))

    def test_real_renders_escape_text_and_save_complete_rebuild_bundle(self):
        calls = []

        def run(command, **kwargs):
            calls.append(command)
            return subprocess.run(command, **kwargs)

        outcome = report.build(self.args(), self.documents(), runner=run, now=NOW)
        self.assertTrue(outcome.ok, getattr(outcome, "error", None))
        data = outcome.value
        page = Path(data["html"])
        self.assertEqual(page.name, "20261128-203040-crosscheck-test.html")
        self.assertEqual(len(calls), 3)  # one entries batch, page and index link
        for command in calls:
            self.assertIn("--strict", command)
            self.assertIn("--check-render", command)
        content = page.read_text(encoding="utf-8")
        self.assertIn("&lt;script id=&quot;injected&quot;&gt;", content)
        self.assertNotIn('<script id="injected">', content)
        self.assertIn("Entries are directed", content)
        self.assertIn("reading aids", content)
        self.assertIn("Generated", content)
        self.assertIn("&#x2398; Copy Context", content)
        for filename in data["panels"]:
            self.assertEqual(
                ET.parse(filename).getroot().tag,
                "{http://www.w3.org/1999/xhtml}section",
            )
        parsed = Links(content)
        self.assertEqual(len(parsed.copies), 2 * len(data["panels"]))
        self.assertEqual(
            json.loads(parsed.copies[0])["a_text"],
            "Definitions: CLI is the command line.\n- The CLI MUST log requests.",
        )
        self.assertIn(TEXT, parsed.copies[1])
        for href in parsed.hrefs:
            self.assertTrue((page.parent / href).is_file(), href)
        sidecar = json.loads(Path(data["sidecar"]).read_text(encoding="utf-8"))
        self.assertEqual(
            sidecar["index_identity"]["sha256"],
            hashlib.sha256(self.index.read_bytes()).hexdigest(),
        )
        sources = {Path(p).name: Path(p) for p in data["sources"]}
        self.assertEqual(sources["index.json"].read_bytes(), self.index.read_bytes())
        self.assertEqual(sources["xc-001.json"].read_bytes(), self.input.read_bytes())
        for original, enriched in zip(
            self.document["data"]["entries"], sidecar["entries"]
        ):
            self.assertEqual({k: enriched[k] for k in original}, original)
        self.assertIn(page.name, data["index_entry"])
        self.assertEqual(
            ET.fromstring(data["index_entry"]).tag, "{http://www.w3.org/1999/xhtml}li"
        )

    def test_panel_bytes_keep_lf_when_text_writes_translate_windows_newlines(self):
        open_path = Path.open

        def windows_open(path, mode="r", *args, **kwargs):
            if mode == "w" and kwargs.get("newline") is None:
                kwargs["newline"] = "\r\n"
            return open_path(path, mode, *args, **kwargs)

        with mock.patch.object(Path, "open", windows_open):
            outcome = report.build(self.args(), self.documents(), now=NOW)
        self.assertTrue(outcome.ok, getattr(outcome, "error", None))
        self.assertTrue(outcome.value["panels"])
        for filename in outcome.value["panels"]:
            raw = Path(filename).read_bytes()
            self.assertIn(b"\n", raw)
            self.assertNotIn(b"\r\n", raw)

    def test_stamp_collisions_and_explicit_rebuild_replace_only_the_owned_bundle(self):
        first = report.build(self.args(), self.documents(), now=NOW).value
        second = report.build(self.args(), self.documents(), now=NOW).value
        self.assertTrue(second["html"].endswith("-2.html"))
        name = Path(first["html"]).stem
        rebuilt = report.build(
            self.args(
                "--name", name, "--restriction-cutoff", "1", "--overlap-cutoff", "1"
            ),
            self.documents(),
            now=NOW,
        )
        self.assertTrue(rebuilt.ok, getattr(rebuilt, "error", None))
        self.assertEqual(rebuilt.value["html"], first["html"])
        self.assertEqual(rebuilt.value["panels"], [])
        self.assertEqual(list((Path(first["html"]).parent / name).glob("*.xhtml")), [])
        self.assertTrue(Path(second["html"]).is_file())
        foreign = self.root / "out" / "foreign"
        foreign.mkdir()
        (foreign / "keep.txt").write_text("owner file")
        refused = report.build(
            self.args("--name", "foreign"), self.documents(), now=NOW
        )
        self.assertEqual(refused.error.code, "REPORT.OUTPUT_CONFLICT")
        self.assertEqual((foreign / "keep.txt").read_text(), "owner file")

    def test_batched_entries_keep_the_separately_rendered_bytes_and_escape_the_marker(
        self,
    ):
        baseline = json.loads(
            (Path(__file__).parent / "fixtures/report-entry-baseline.json").read_text(
                encoding="utf-8"
            )
        )
        target = self.root / "entries.xhtml"
        rendered = report.render(
            shutil.which("sc-compose"),
            "entry.xhtml.j2",
            {"entries": baseline["entries"]},
            target,
            self.root,
            subprocess.run,
        )
        self.assertTrue(rendered.ok, rendered)
        sections = rendered.value.removesuffix("\n</entries>").split(
            "\n<!-- entry -->\n"
        )[1:]
        self.assertEqual(sections, baseline["sections"])

    def test_template_nested_fields_are_exactly_the_panel_vars_keys(self):
        template = (report.TEMPLATES / "entry.xhtml.j2").read_text(encoding="utf-8")
        fields = set(re.findall(r"\bentry\.([a-z_]+)\b", template))
        _model, _copies, restrictions, _overlap = report.prepare(
            self.args(), self.documents()
        ).value
        self.assertEqual(
            fields, set(report.panel_vars(restrictions[0], "restriction", 1))
        )

    def test_no_entries_skips_the_entries_render(self):
        self.document["data"].update(entries=[], pairs=0, requests=0)
        self.write()
        calls = []

        def runner(command, **kwargs):
            calls.append(command)
            return subprocess.run(command, **kwargs)

        built = report.build(self.args(), self.documents(), runner=runner, now=NOW)
        self.assertTrue(built.ok, built)
        self.assertEqual(built.value["panels"], [])
        self.assertEqual(len(calls), 2)

    def test_failed_entries_batch_publishes_no_report(self):
        failed = report.build(
            self.args(),
            self.documents(),
            now=NOW,
            runner=lambda command, **kwargs: subprocess.CompletedProcess(
                command, 2, "", "controlled entries refusal"
            ),
        )
        self.assertFalse(failed.ok)
        self.assertEqual(failed.error.code, "RENDER.FAILED")
        self.assertIn("entry.xhtml.j2", failed.error.message)
        self.assertEqual(list((self.root / "out").iterdir()), [])

    def test_renderer_failure_preserves_the_existing_report(self):
        first = report.build(
            self.args("--name", "report"), self.documents(), now=NOW
        ).value
        original = Path(first["html"]).read_bytes()
        with mock.patch.object(report.subprocess, "run") as forbidden:
            failed = report.build(
                self.args("--name", "report"),
                self.documents(),
                now=NOW,
                runner=lambda *a, **k: subprocess.CompletedProcess(
                    a[0], 2, "", "controlled renderer refusal"
                ),
            )
        forbidden.assert_not_called()
        self.assertEqual(failed.error.code, "RENDER.FAILED")
        self.assertEqual(Path(first["html"]).read_bytes(), original)
        self.assertFalse(list((self.root / "out").glob(".crosscheck-build-*")))

    def test_publication_failure_or_interrupt_restores_the_previous_bundle(self):
        for failure in (OSError("controlled publication failure"), KeyboardInterrupt()):
            for phase in ("before-sidecar", "after-backup", "after-publish"):
                with self.subTest(failure=type(failure).__name__, phase=phase):
                    case = self.root / (type(failure).__name__ + phase)
                    out, stage = case / "out", case / "stage"
                    out.mkdir(parents=True)
                    stage.mkdir()
                    for folder, text in ((out, "old"), (stage, "new")):
                        (folder / "report").mkdir()
                        (folder / "report/panel.xhtml").write_text(text)
                        (folder / "report.json").write_text(
                            json.dumps({"schema": report.SCHEMA, "value": text})
                        )
                        (folder / "report.html").write_text(text)
                    rename = Path.rename
                    injected = False

                    def fault(path, target):
                        nonlocal injected
                        selected = (
                            (
                                phase == "before-sidecar"
                                and path == stage / "report.json"
                            )
                            or (phase == "after-backup" and path == out / "report")
                            or (phase == "after-publish" and path == stage / "report")
                        )
                        if selected and not injected:
                            injected = True
                            if phase != "before-sidecar":
                                rename(path, target)
                            raise failure
                        return rename(path, target)

                    with mock.patch.object(Path, "rename", new=fault):
                        with self.assertRaises(type(failure)):
                            report.publish(stage, out, "report")
                    self.assertTrue(injected)
                    self.assertEqual((out / "report.html").read_text(), "old")
                    self.assertEqual((out / "report/panel.xhtml").read_text(), "old")
                    self.assertEqual(
                        json.loads((out / "report.json").read_text())["value"], "old"
                    )

    def test_invalid_data_is_refused_before_rendering(self):
        cases = []
        for field, value in [
            ("overlap_p", True),
            ("overlap_p", float("inf")),
            ("statement_index", 99),
            ("statement", "different text"),
        ]:
            doc = copy.deepcopy(self.document)
            doc["data"]["entries"][0][field] = value
            cases.append(doc)
        for mutate in (
            lambda d: d["data"].update(dry_run=True),
            lambda d: d["data"].update(pairs=99),
            lambda d: d["data"]["entries"][0]["relation"].pop("both"),
            lambda d: d.update(success=False),
        ):
            doc = copy.deepcopy(self.document)
            mutate(doc)
            cases.append(doc)
        for doc in cases:
            with self.subTest(document=doc):
                self.write(document=doc)
                with mock.patch.object(
                    report.shutil,
                    "which",
                    side_effect=AssertionError("no renderer lookup on invalid input"),
                ):
                    self.assertEqual(
                        report.build(self.args(), self.documents(), now=NOW).error.code,
                        "REPORT.INPUT",
                    )

    @unittest.skipUnless(
        HAS_YAML, "PyYAML is not installed; settings lookup/set tests need it"
    )
    def test_settings_default_parent_resolution_and_setter_preserve_consent(self):
        args = self.args()
        args.out = ""
        self.assertEqual(
            report.location(args, NOW).value[0], self.root / "site/reports/judge-jev"
        )
        path = self.root / ".sc/judge-jev/settings.yaml"
        path.parent.mkdir(parents=True)
        path.write_text(
            "schema_version: 1\nallow_remote_judge: false\nreports_dir: site/review\n"
        )
        child = self.root / "nested"
        child.mkdir()
        args.repository_root = str(child)
        self.assertEqual(report.location(args, NOW).value[0], self.root / "site/review")
        (self.root / ".git").mkdir()
        updated = settings.set_value(child, "reports_dir", "site/new folder")
        self.assertTrue(updated.ok, getattr(updated, "error", None))
        self.assertEqual(
            settings.read_settings_file(path).value.reports_dir, "site/new folder"
        )
        self.assertIs(settings.read_settings_file(path).value.allow_remote_judge, False)
        args.out = str(self.root / "owner-named")
        self.assertEqual(report.location(args, NOW).value[0], self.root / "owner-named")
        for invalid in (
            "",
            " /absolute",
            "/absolute",
            "C:\\reports",
            "\\server\\reports",
            "bad\npath",
            "../outside",
            "site/../outside",
        ):
            self.assertEqual(
                settings.set_value(child, "reports_dir", invalid).error.code,
                "VALIDATION.INPUT",
            )

    def test_reports_folder_is_relative_under_both_path_flavours(self):
        for flavour in (PurePosixPath, PureWindowsPath):
            with (
                self.subTest(flavour=flavour.__name__),
                mock.patch.object(paths, "Path", flavour),
            ):
                for value in (
                    "/absolute",
                    "\\absolute",
                    "C:\\reports",
                    "C:reports",
                    "//server/share",
                    "\\\\server\\share",
                    "../outside",
                    "site/../outside",
                    "site\\..\\outside",
                ):
                    self.assertIsNotNone(paths.reports_dir_problem(value), value)
                for value in ("site/reports", "site/custom reports", "reports"):
                    self.assertIsNone(paths.reports_dir_problem(value), value)

    def test_public_example_rebuilds_from_exact_real_inputs(self):
        if not (HAS_YAML and HAS_COMPOSE_WHEEL):
            reason = "the offline example installer needs both PyYAML and the sc-compose Python wheel"
            if os.environ.get("JUDGE_JEV_REQUIRE_SC_COMPOSE") == "1":
                self.fail(reason)
            self.skipTest(reason)
        root = Path(__file__).resolve().parents[2]
        example = root / "site/examples/crosscheck-report"
        provenance = json.loads(
            (example / "inputs/source.json").read_text(encoding="utf-8")
        )
        for name, digest in provenance["sha256"].items():
            self.assertEqual(
                hashlib.sha256((example / "inputs" / name).read_bytes()).hexdigest(),
                digest,
            )
        installer = (root / "plugins/sc-judge-jev/install.py").read_text(
            encoding="utf-8"
        )
        spec = re.search(r'^SC_DECIDR_SPEC = "(.+)"$', installer, re.M).group(1)
        self.assertIn(
            f"--with '{spec}'",
            (example / "README.md").read_text(encoding="utf-8"),
            "the documented command supplies the wheel the installer needs",
        )
        environment = {
            k: v
            for k, v in os.environ.items()
            if k not in ("TYPESAFE_API_KEY", "SC_PROJECT")
        }
        result = subprocess.run(
            [
                sys.executable,
                str(example / "run.py"),
                "--output",
                str(self.root / "example"),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=environment,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(result.stdout)["data"]
        self.assertEqual(
            data["totals"],
            {
                "records": 42,
                "entries": 613,
                "requests": 89,
                "restriction_shown": 4,
                "overlap_shown": 6,
            },
        )
        model = json.loads(Path(data["sidecar"]).read_text(encoding="utf-8"))
        raw_entries = [
            entry
            for source in model["inputs"]
            for entry in source["result"]["data"]["entries"]
        ]
        self.assertEqual(len(raw_entries), 613)
        for raw, enriched in zip(raw_entries, model["entries"]):
            self.assertEqual({key: enriched[key] for key in raw}, raw)
        expected_files = {Path("report.html"), Path("report.json")}
        expected_files.update(
            path.relative_to(example)
            for path in (example / "report").rglob("*")
            if path.is_file()
        )
        actual_root = self.root / "example"
        actual_files = {
            path.relative_to(actual_root)
            for path in actual_root.rglob("*")
            if path.is_file()
        }
        self.assertEqual(actual_files, expected_files)
        for relative in sorted(expected_files):
            self.assertEqual(
                (actual_root / relative).read_bytes(),
                (example / relative).read_bytes(),
                str(relative),
            )

    def test_public_example_cannot_skip_missing_dependencies_in_required_ci(self):
        for yaml, compose in ((False, True), (True, False), (False, False)):
            for required in ("0", "1"):
                with self.subTest(yaml=yaml, compose=compose, required=required):
                    with (
                        mock.patch.dict(
                            os.environ, JUDGE_JEV_REQUIRE_SC_COMPOSE=required
                        ),
                        mock.patch(__name__ + ".HAS_YAML", yaml),
                        mock.patch(__name__ + ".HAS_COMPOSE_WHEEL", compose),
                    ):
                        case = type(self)(
                            "test_public_example_rebuilds_from_exact_real_inputs"
                        )
                        result = unittest.TestResult()
                        case.run(result)
                    self.assertEqual(result.errors, [])
                    self.assertEqual(len(result.failures), int(required == "1"))
                    self.assertEqual(len(result.skipped), int(required == "0"))
                    message = (
                        result.failures[0][1]
                        if result.failures
                        else result.skipped[0][1]
                    )
                    self.assertIn(
                        "needs both PyYAML and the sc-compose Python wheel", message
                    )

    def test_cli_usage_cutoff_dependency_and_cancellation_envelopes(self):
        for extra in (
            ["--restriction-cutoff", "nan"],
            ["--overlap-cutoff", "2"],
            ["--name", "../bad"],
        ):
            code, out = self.main(*extra)
            self.assertEqual((code, out["error"]["code"]), (2, "VALIDATION.INPUT"))
        with mock.patch.object(report.shutil, "which", return_value=None):
            self.assertEqual(
                report.build(self.args(), self.documents(), now=NOW).error.code,
                "DEPENDENCY.SC_COMPOSE",
            )
        out = io.StringIO()
        with (
            mock.patch.object(report, "stored", side_effect=KeyboardInterrupt),
            contextlib.redirect_stdout(out),
        ):
            code = report.run_main(
                lambda: report.main(["run-1", "--index", str(self.index)])
            )
        self.assertEqual(code, 130)
        self.assertEqual(json.loads(out.getvalue())["error"]["code"], "CANCELED")

    def test_a_run_is_rebuilt_from_its_id_and_a_damaged_one_is_a_mismatch(self):
        argv = ["--index", str(self.index), "--out", str(self.root / "out")]

        def main(*extra):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = report.main([run_id, *argv, *extra], now=NOW)
            return code, json.loads(output.getvalue())

        def bundle():
            return {
                path.relative_to(self.root): path.read_bytes()
                for path in (self.root / "out").rglob("*")
                if path.is_file()
            }

        with Loopback(lambda body: answer_maps(body["questions"])) as live:
            self.write({**INDEX, "diagnostics": {"issues": []}})
            code, out = run_cli(
                ["crosscheck", "--req", A, "--against-all", "--split", *argv[:2]]
            )
            self.assertEqual(code, 0, out)
            run_id = out["data"]["run_id"]
            sent = len(live.bodies)
            code, first = main("--overlap-cutoff", "0")
            self.assertEqual(code, 0, first)
            made = bundle()
            name = Path(first["data"]["html"]).stem
            code, rebuilt = main("--overlap-cutoff", "0", "--name", name)
            self.assertEqual((code, rebuilt), (0, first))
            self.assertEqual((bundle(), len(live.bodies)), (made, sent))
            database = report.jev_store.open_tables().value
            try:
                for change in (
                    "INSERT INTO result_sessions SELECT run_id, seq, 9, "
                    "session_id, role FROM result_sessions WHERE run_id = ?",
                    "DELETE FROM result_sessions WHERE run_id = ?",
                ):
                    self.assertTrue(database.execute(change, [run_id])["ok"])
                    code, refused = main()
                    self.assertEqual(
                        (code, refused["error"]["code"]),
                        (2, "INPUT.RUN_MISMATCH"),
                        refused,
                    )
            finally:
                del database
            self.assertEqual(bundle(), made)

    def test_a_stored_run_is_reported_and_an_unknown_run_is_refused(self):
        argv = ["--index", str(self.index), "--out", str(self.root / "out")]
        with Loopback(lambda body: answer_maps(body["questions"])):
            self.write({**INDEX, "diagnostics": {"issues": []}})
            code, crosschecked = run_cli(
                ["crosscheck", "--req", A, "--against-all", "--split", *argv[:2]]
            )
            self.assertEqual(code, 0, crosschecked)
            outputs = []
            for run_id in (crosschecked["data"]["run_id"], "run-of-nobody"):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    code = report.main([run_id, *argv, "--overlap-cutoff", "0"])
                outputs.append((code, json.loads(output.getvalue())))
        (code, out), (refused, error) = outputs
        self.assertEqual((code, out["data"]["totals"]["entries"]), (0, 2), out)
        sidecar = json.loads(Path(out["data"]["sidecar"]).read_text(encoding="utf-8"))
        self.assertEqual(sidecar["inputs"][0]["result"], crosschecked)
        self.assertEqual(
            (refused, error["error"]["code"]), (2, "INPUT.RUN_MISSING"), error
        )


if __name__ == "__main__":
    unittest.main()
