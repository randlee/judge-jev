"""The rendered quality-tree panels must say exactly what the shipped tree files do. Offline: no model call.

The checks read the RENDERED panel (its data- attributes), not the generator's variables, and compare it with an
independent walk of the tree file: every combination of answers is run through the tree's rules and must land on
exactly one drawn path with the same verdict. A panel rendered from another tree, or edited by hand, fails.
"""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

from sc_compose_110_stub import sc_compose_110

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import render_quality_panels as panels  # pyright: ignore[reportMissingImports]  (scripts/ is put on sys.path above)

REQUIRE = os.environ.get("JUDGE_JEV_REQUIRE_SC_COMPOSE") == "1"


def _list(value):
    return value if isinstance(value, list) else [value]


def verdict(tree, answers):
    """In a node the first rule that matches decides. Returns (verdict, nodes visited)."""
    node_id, visited = tree["start"], []
    while True:
        node = tree["nodes"][node_id]
        if "verdict" in node:
            return node["verdict"], visited
        visited.append(node_id)
        for rule in node.get("next", []):
            if all(answers[q] in _list(c) for q, c in rule.get("when", {}).items()):
                node_id = rule["goto"]
                break
        else:
            for rule in node["verdict_rules"]:
                anyof = rule.get("any", {})
                if not anyof or any(answers[q] in _list(c) for q, c in anyof.items()):
                    return rule["verdict"], visited


def gate_questions(tree):
    found = {}
    for node_id, node in tree["nodes"].items():
        used = [q for r in node.get("next", []) for q in r.get("when", {})] + [
            q for r in node.get("verdict_rules", []) for q in r.get("any", {})
        ]
        for q in dict.fromkeys(used):
            found[q] = (node_id, list(node["questions"][q]["criteria"]))
    return found


def drawn_paths(panel):
    return [
        (
            {
                c.get("data-question"): c.get("data-choices").split("|")
                if c.get("data-choices")
                else None
                for c in row
                if c.get("data-question")
            },
            row.get("data-verdict"),
        )
        for row in panel.iter("div")
        if row.get("data-path")
    ]


def mismatches(tree, panel):
    """Answer combinations whose drawn path is missing, doubled or ends in the wrong verdict."""
    gates, paths, wrong = gate_questions(tree), drawn_paths(panel), []
    names = list(gates)
    for combo in itertools.product(*(gates[q][1] for q in names)):
        answers = dict(zip(names, combo))
        want, visited = verdict(tree, answers)
        hits = [
            v
            for cells, v in paths
            if all(
                cells[q] is None or answers[q] in cells[q]
                for q in names
                if gates[q][0] in visited
            )
            and all(cells[q] is None for q in names if gates[q][0] not in visited)
        ]
        if hits != [want]:
            wrong.append((answers, want, hits))
    return wrong


class QualityPanels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not panels.sc_compose_available():
            if REQUIRE:
                raise AssertionError(
                    "JUDGE_JEV_REQUIRE_SC_COMPOSE=1 but sc-compose is unavailable"
                )
            raise unittest.SkipTest("sc-compose is not installed")
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.page = panels.page(cls.out, list(panels.EXAMPLES))

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "tmp"):
            cls.tmp.cleanup()

    def tree_and_panel(self, kind):
        raw = (panels.QUESTIONS / f"quality-{kind}.json").read_bytes()
        return (
            raw,
            json.loads(raw),
            ET.parse(self.out / f"tree-{kind}.panel.xhtml").getroot(),
        )

    def test_each_panel_matches_its_tree(self):
        for kind in panels.KINDS:
            with self.subTest(kind=kind):
                raw, tree, panel = self.tree_and_panel(kind)
                self.assertEqual(
                    panel.get("data-sha256"), hashlib.sha256(raw).hexdigest()
                )
                drawn = {
                    (d.get("data-node"), d.get("data-question"), c.get("data-choice"))
                    for d in panel.iter("div")
                    if d.get("data-node")
                    for c in d.iter("span")
                    if c.get("data-choice") is not None
                }
                self.assertEqual(
                    drawn,
                    {
                        (node, q, c)
                        for q, (node, choices) in gate_questions(tree).items()
                        for c in choices
                    },
                )
                self.assertEqual(mismatches(tree, panel), [])

    def test_a_changed_rule_is_caught(self):
        _, tree, panel = self.tree_and_panel("req")
        tree["nodes"]["wave-1"]["next"][1]["when"]["checkable"] = [
            "no"
        ]  # "needs a measure" no longer stops
        self.assertTrue(mismatches(tree, panel))

    def test_a_hand_edited_verdict_is_caught(self):
        _, tree, panel = self.tree_and_panel("adr")
        next(row for row in panel.iter("div") if row.get("data-path") == "2").set(
            "data-verdict", "yes"
        )
        self.assertTrue(mismatches(tree, panel))

    def test_every_gate_question_has_a_title(self):
        labels = json.loads(
            (panels.TEMPLATES / "labels.json").read_text(encoding="utf-8")
        )["checks"]
        for kind in panels.KINDS:
            _, tree, _ = self.tree_and_panel(kind)
            self.assertEqual([q for q in gate_questions(tree) if q not in labels], [])

    def test_page_holds_every_panel_and_names_each_fixed_record(self):
        page = ET.parse(self.page).getroot()
        ids = {s.get("id") for s in page.iter("{http://www.w3.org/1999/xhtml}section")}
        self.assertEqual(
            ids,
            {
                "tree-req",
                "tree-nfr",
                "tree-adr",
                "fix-REQ-SAG-0702",
                "fix-NFR-SAG-0004",
                "fix-ADR-SAG-0018",
            },
        )

    def test_committed_panels_match_fresh_render(self):
        committed = ROOT / "site/examples/quality-panels"
        fresh = sorted(p.name for p in self.out.iterdir())
        self.assertEqual(
            sorted(p.name for p in committed.iterdir()),
            fresh,
            "refresh with: python scripts/render_quality_panels.py site/examples/quality-panels",
        )
        for name in fresh:
            with self.subTest(name=name):
                self.assertEqual(
                    (committed / name).read_bytes(),
                    (self.out / name).read_bytes(),
                    "refresh with: python scripts/render_quality_panels.py site/examples/quality-panels",
                )

    def test_main_default_and_empty_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            default, empty = Path(tmp) / "default", Path(tmp) / "empty"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(panels.main([str(default)]), 0)
                self.assertEqual(panels.main([str(empty), "--changes"]), 0)
            self.assertEqual(
                sorted(p.name for p in default.iterdir()),
                sorted(p.name for p in self.out.iterdir()),
            )
            self.assertEqual(
                sorted(p.name for p in empty.iterdir()),
                [
                    "index.html",
                    "tree-adr.panel.xhtml",
                    "tree-nfr.panel.xhtml",
                    "tree-req.panel.xhtml",
                ],
            )


class ChangesInput(unittest.TestCase):
    """A bad --changes file is refused with a typed error before anything renders. Needs no sc-compose."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.good = json.loads(panels.EXAMPLES[0].read_text(encoding="utf-8"))

    def refused(self, data, code, *fragments):
        bad = self.d / "bad.json"
        bad.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        out = self.d / "out"
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            got = panels.main(
                [str(out), "--changes", str(panels.EXAMPLES[0]), str(bad)]
            )
        error = json.loads(stdout.getvalue())["error"]
        self.assertEqual((got, error["code"]), (2, code), error)
        for fragment in (str(bad), *fragments):
            self.assertIn(fragment, error["message"])
        self.assertTrue(error["suggested_action"])
        self.assertFalse(
            out.exists()
        )  # refused before rendering, though the other file is valid

    def test_missing_file(self):
        out = self.d / "out"
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            got = panels.main([str(out), "--changes", str(self.d / "nope.json")])
        error = json.loads(stdout.getvalue())["error"]
        self.assertEqual((got, error["code"]), (2, "INPUT.MISSING"))
        self.assertIn(str(self.d / "nope.json"), error["message"])
        self.assertFalse(out.exists())

    def test_unparsable_file(self):
        self.refused(b'{"record": ', "INPUT.MALFORMED", "line 1")
        self.refused(b"\xff\xfe", "INPUT.MALFORMED", "UTF-8")

    def test_missing_field(self):
        del self.good["record"]["title"]
        self.refused(self.good, "INPUT.MALFORMED", "record.title", "missing")

    def test_wrong_type_and_enum(self):
        cases = {
            "edits[0].fault": lambda g: g["edits"][0].__setitem__("fault", 3),
            "record.kind": lambda g: g["record"].__setitem__("kind", "rfc"),
            "edits[0].segments[0].t": lambda g: g["edits"][0].__setitem__(
                "segments", [{"t": "x", "text": ""}]
            ),
            "edits": lambda g: g.__setitem__("edits", {}),
        }
        for field, spoil in cases.items():
            with self.subTest(field):
                good = json.loads(json.dumps(self.good))
                spoil(good)
                self.refused(good, "INPUT.MALFORMED", field)

    def test_unsafe_record_id(self):
        for rid in ("../escape", "a/b", "", "x y"):
            with self.subTest(rid):
                self.good["record"]["id"] = rid
                self.refused(self.good, "INPUT.MALFORMED", "record.id")

    def test_same_record_in_two_files(self):
        first = self.d / "first.json"
        first.write_text(json.dumps(self.good), encoding="utf-8")
        self.good["record"]["title"] = "another"  # same kind and id, different file
        bad = self.d / "bad.json"
        bad.write_text(json.dumps(self.good), encoding="utf-8")
        out, stdout = self.d / "out", io.StringIO()
        with redirect_stdout(stdout):
            got = panels.main([str(out), "--changes", str(first), str(bad)])
        error = json.loads(stdout.getvalue())["error"]
        self.assertEqual((got, error["code"]), (2, "INPUT.MALFORMED"))
        self.assertIn("record.id", error["message"])
        self.assertIn(str(bad), error["message"])
        self.assertFalse(out.exists())

    def test_two_records_of_one_kind_get_their_own_panels(self):
        if not panels.sc_compose_available():
            self.skipTest("sc-compose is not installed")
        files = []
        for rid in ("REQ-T-0001", "REQ-T-0002"):
            self.good["record"]["id"] = rid
            f = self.d / f"{rid}.json"
            f.write_text(json.dumps(self.good), encoding="utf-8")
            files.append(str(f))
        out = self.d / "out"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(panels.main([str(out), "--changes", *files]), 0)
        page = ET.parse(out / "index.html").getroot()
        ids = {s.get("id") for s in page.iter("{http://www.w3.org/1999/xhtml}section")}
        self.assertTrue({"fix-REQ-T-0001", "fix-REQ-T-0002"} <= ids, ids)

    def test_optional_fields_default_and_extras_are_ignored(self):
        edit = {k: "" for k in panels.EDIT_FIELDS}
        self.good["edits"] = [dict(edit, extra=1)]
        bad = self.d / "ok.json"
        bad.write_text(json.dumps(self.good), encoding="utf-8")
        loaded = panels.load_changes(bad)["edits"][0]
        self.assertEqual(
            {k: loaded[k] for k in (*panels.EDIT_OPTIONAL, "segments", "added")},
            {**{k: "" for k in panels.EDIT_OPTIONAL}, "segments": [], "added": []},
        )


class ScCompose110RenderingTests(unittest.TestCase):
    def test_main_rejects_an_old_sc_compose_wheel_with_an_actionable_error(self):
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(panels.shutil, "which", return_value=None),
            mock.patch.object(panels.metadata, "version", return_value="1.9.0"),
            redirect_stderr(io.StringIO()) as stderr,
        ):
            result = panels.main([tmp])

        self.assertEqual(result, 2)
        self.assertIn(
            "sc-compose >=1.10.1 is required; found 1.9.0 (Python wheel)",
            stderr.getvalue(),
        )

    def test_render_uses_create_and_accepts_rendered_text(self):
        sc_compose = sc_compose_110(rendered_text="<html/>\n")
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "panel.xhtml"
            with (
                mock.patch.object(panels.shutil, "which", return_value=None),
                mock.patch.dict(sys.modules, {"sc_compose": sc_compose}),
            ):
                rendered = panels.render("quality-tree-panel.xhtml.j2", {}, output)

            self.assertEqual(rendered, "<html/>\n")
            self.assertEqual(sc_compose.calls, ["mode", "request", "compose"])

    def test_render_normalizes_scerror_values(self):
        for failed_at in ("mode", "request", "compose"):
            with self.subTest(failed_at=failed_at):
                sc_compose = sc_compose_110(fail_at=failed_at)
                with tempfile.TemporaryDirectory() as tmp:
                    output = Path(tmp) / "panel.xhtml"
                    with (
                        mock.patch.object(panels.shutil, "which", return_value=None),
                        mock.patch.dict(sys.modules, {"sc_compose": sc_compose}),
                        self.assertRaisesRegex(
                            ValueError, f"synthetic {failed_at} failure"
                        ),
                    ):
                        panels.render("quality-tree-panel.xhtml.j2", {}, output)
                    self.assertFalse(output.exists())

    def test_installer_and_panel_110_helpers_stay_in_parity(self):
        from test_install import inst

        def outcome(adapter, module, call, *args):
            try:
                return ("ok", adapter(module, call, *args))
            except Exception as exc:
                return ("error", type(exc).__name__, exc.args)

        module = sc_compose_110()
        success = (module, module.ComposeMode.file, "same-template")
        module = sc_compose_110(fail_at="compose")
        sc_error = (module, module.compose_file, None)
        for label, case in (
            ("success", success),
            ("ScError", sc_error),
        ):
            with self.subTest(label=label):
                module, call, *args = case
                self.assertEqual(
                    outcome(inst._compose_call, module, call, *args),
                    outcome(panels._compose_call, module, call, *args),
                )


if __name__ == "__main__":
    unittest.main()
