"""REQ-JEV-0226: a routing-only question (``obligations``) is still asked and its choice selects the next group, but it
never gates. Only ``checkable``, and ``joined_by`` when asked, count toward the 0.6 confidence gate.

Each case runs three ``jev_judge.py quality --no-cache`` runs on a loopback provider with fixed answers for both shipped
trees, then the installed ``jev_gate.py`` over the three stored runs. Jev is never called; every input is fixed, so the outcome is deterministic.
"""

import json
import sys
import unittest

from child_support import run_child
from jev_support import Loopback, served  # puts the rendered scripts on sys.path
from layout_support import SCRIPTS
import jev_graph  # noqa: E402
import jev_judge as jj  # noqa: E402
from result import Ok  # noqa: E402

from test_jev_judge import answer, run_cli, write  # noqa: E402
from test_quality import INDEX, QUESTIONS, QualityCase, requirement, tree_answers  # noqa: E402

GATE = SCRIPTS / "jev_gate.py"
TREES = {
    "req": ("--req", "REQ-R-0001", "quality-req.json"),
    "nfr": ("--nfr", "NFR-R-0001", "quality-nfr.json"),
}


def tree(name):
    return json.loads((QUESTIONS / name).read_text(encoding="utf-8"))


class Marker(unittest.TestCase):
    def test_both_trees_mark_obligations_routing_in_json_and_turtle_alike(self):
        for name in ("quality-req", "quality-nfr"):
            with self.subTest(name):
                shipped = tree(f"{name}.json")
                self.assertEqual(shipped["nodes"]["wave-1"]["routing"], ["obligations"])
                self.assertNotIn("routing", shipped["nodes"]["wave-2"])
                loaded = jev_graph.load_tree(QUESTIONS / f"{name}.ttl")
                assert isinstance(loaded, Ok), loaded
                compiled = jev_graph.tree_to_quality_json(loaded.value)
                self.assertEqual(
                    compiled["nodes"]["wave-1"].get("routing"), ["obligations"]
                )


class RoutingNotGated(QualityCase):
    def setUp(self):
        super().setUp()
        records = [
            requirement("REQ-R-0001", "A thing MUST hold."),
            {**requirement("NFR-R-0001", "A run MUST finish in 5 s."), "title": "Fast"},
        ]
        self.index = write(self.d, "index.json", {**INDEX, "requirements": records})

    def runs(self, kind, obligations, p_routing, **overrides):
        """Three identical quality runs of one statement: obligations answered ``obligations`` at confidence
        ``p_routing``; every other question its passing option at 0.9 unless overridden as ``qid=(choice, p)``."""
        flag, rid, name = TREES[kind]
        w1 = tree(name)["nodes"]["wave-1"]["questions"]
        wave1 = tree_answers(name)
        wave1["obligations"] = answer(
            obligations, p=p_routing, options=list(w1["obligations"]["criteria"])
        )
        wave2 = tree_answers(name, "wave-2")
        for answers, node in ((wave1, "wave-1"), (wave2, "wave-2")):
            questions = tree(name)["nodes"][node]["questions"]
            for qid, (choice, p) in overrides.items():
                if qid in questions:
                    answers[qid] = answer(
                        choice, p=p, options=list(questions[qid]["criteria"])
                    )
        ids, results = [], []
        fixture = {f"{rid}.s1/wave-1": wave1, f"{rid}.s1/wave-2": wave2}
        with Loopback(served(fixture)):
            for _ in range(3):
                code, out = run_cli(
                    ["quality", flag, rid, "--index", self.index, "--no-cache"]
                )
                self.assertEqual(code, 0, out)
                ids.append(out["data"]["run_id"])
                results.append(out["data"]["results"][0])
            proc = run_child(
                [sys.executable, str(GATE), *ids], text=True, encoding="utf-8"
            )
        self.assertEqual((proc.returncode, proc.stderr), (0, ""), proc.stdout)
        (record,) = json.loads(proc.stdout)["data"]["records"]
        return results, record

    def summary(self, record):
        return {
            a["question"]: (
                a["choice"],
                a["median"],
                a["gating"],
                a.get("routing", False),
            )
            for a in record["answers"]
        }

    def test_a_low_routing_answer_still_routes_and_never_gates(self):
        for kind in TREES:
            for p in (0.0, 0.4):
                with self.subTest(kind=kind, p=p, obligations="1"):
                    results, record = self.runs(kind, "1", p)
                    self.assertEqual(
                        [(r["verdict"], r["path"]) for r in results],
                        [("yes", ["wave-1", "yes"])] * 3,
                    )
                    self.assertEqual(
                        self.summary(record),
                        {
                            "obligations": ("1", p, False, True),
                            "checkable": ("yes", 0.9, True, False),
                        },
                    )
                    self.assertEqual(
                        (record["low"], record["lowest"]["question"], record["pass"]),
                        ([], "checkable", True),
                    )
                for many in ("2", "3", "4+"):
                    with self.subTest(kind=kind, p=p, obligations=many):
                        results, record = self.runs(kind, many, p)
                        self.assertEqual(
                            [[w["node"] for w in r["waves"]] for r in results],
                            [["wave-1", "wave-2"]] * 3,
                        )
                        self.assertEqual({r["verdict"] for r in results}, {"yes"})
                        summary = self.summary(record)
                        self.assertEqual(summary["obligations"], (many, p, False, True))
                        self.assertTrue(summary["joined_by"][2])
                        self.assertEqual((record["low"], record["pass"]), ([], True))
                        self.assertNotEqual(record["lowest"]["question"], "obligations")

    def test_a_low_checkable_still_fails(self):
        for kind in TREES:
            with self.subTest(kind):
                _, record = self.runs(kind, "1", 0.0, checkable=("yes", 0.4))
                self.assertEqual(
                    [(low["question"], low["median"]) for low in record["low"]],
                    [("checkable", 0.4)],
                )
                self.assertFalse(record["pass"])

    def test_a_low_joined_by_still_fails(self):
        for kind in TREES:
            with self.subTest(kind):
                joined = next(
                    iter(
                        tree(TREES[kind][2])["nodes"]["wave-2"]["questions"][
                            "joined_by"
                        ]["criteria"]
                    )
                )
                results, record = self.runs(kind, "2", 0.4, joined_by=(joined, 0.4))
                self.assertEqual(
                    [[w["node"] for w in r["waves"]] for r in results],
                    [["wave-1", "wave-2"]] * 3,
                )
                self.assertEqual(
                    [(low["question"], low["median"]) for low in record["low"]],
                    [("joined_by", 0.4)],
                )
                self.assertFalse(record["pass"])


class WaveModel(unittest.TestCase):
    def test_a_routing_id_that_is_not_a_question_of_the_wave_is_refused(self):
        node = dict(tree("quality-req.json")["nodes"]["wave-1"], routing=["nope"])
        with self.assertRaisesRegex(ValueError, "routing.nope"):
            jj.Wave.model_validate(node)
