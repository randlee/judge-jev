"""REQ-JEV-0226 borderline gate: with threshold t, a gating median m with t - 0.05 <= m < t + 0.05 passes and is flagged
``borderline`` for a human look; m < t - 0.05 fails. The flag never fails a record or repairs a failing one.

Every case writes three complete, comparable run files with fixed confidences and runs the installed ``jev_gate.py``.
Medians are fixed by construction (the middle of three listed values). Band edges are decided by the gate on exact
decimals, so the expected outcomes below are exact (no epsilon), and no live model, clock or ordering is involved.
"""

from pathlib import Path

from test_jev_gate import GateCase


def result(verdict, answers, record_id="REQ-B-0001"):
    """A quality result with one statement; ``answers`` is ``{question: (choice, confidence, extra fields)}``."""
    return {
        "record": {"id": record_id, "kind": "req"},
        "verdict": verdict,
        "waves": [
            {
                "node": "wave-1",
                "per": "statement",
                "verdict": verdict,
                "reason": [
                    {
                        "statement": {
                            "index": 1,
                            "modal": "Must",
                            "text": "X MUST do A.",
                        },
                        "answers": [
                            {"id": q, "choice": c, "confidence": p, **extra}
                            for q, (c, p, extra) in answers.items()
                        ],
                    }
                ],
            }
        ],
    }


class Borderline(GateCase):
    def runs(self, per_run, verdicts=("yes", "yes", "yes"), *argv):
        """Gate three runs; ``per_run`` maps a question id to its three confidences (or ``(confidences, extra)``)."""
        files = []
        for i, verdict in enumerate(verdicts):
            answers = {}
            for q, spec in per_run.items():
                confidences, extra = spec if isinstance(spec[0], tuple) else (spec, {})
                answers[q] = ("yes", confidences[i], extra)
            files.append(self.write(f"b{i}.json", [result(verdict, answers)]))
        data = self.gate(*argv, *files)
        (record,) = data["records"]
        return data, record, {a["question"]: a for a in record["answers"]}

    def test_fixed_medians_at_the_default_threshold(self):
        # (median, pass, borderline): 0.549 is below the band, 0.55 its inclusive lower edge, 0.65 its exclusive upper
        cases = [
            (0.549, False, False),
            (0.55, True, True),
            (0.60, True, True),
            (0.649, True, True),
            (0.65, True, False),
        ]
        for m, passed, flagged in cases:
            with self.subTest(median=m):
                data, record, answers = self.runs({"checkable": (0.3, m, 0.95)})
                a = answers["checkable"]
                self.assertEqual((a["median"], a["borderline"]), (m, flagged))
                self.assertEqual(
                    (record["pass"], record["borderline"]), (passed, flagged)
                )
                self.assertEqual(data["band"], {"lower": 0.55, "upper": 0.65})
                self.assertEqual(data["threshold"], 0.6)
                self.assertEqual(
                    [x["question"] for x in record["low"]],
                    [] if passed else ["checkable"],
                )
                self.assertEqual(
                    record["lowest"]["median"], m
                )  # as measured, not clamped
                if flagged:
                    self.assertEqual(
                        {
                            k: a[k]
                            for k in (
                                "statement",
                                "question",
                                "human_review",
                                "threshold",
                                "band",
                            )
                        },
                        {
                            "statement": 1,
                            "question": "checkable",
                            "human_review": True,
                            "threshold": 0.6,
                            "band": {"lower": 0.55, "upper": 0.65},
                        },
                    )
                    self.assertEqual(
                        [x["question"] for x in record["borderline_answers"]],
                        ["checkable"],
                    )
                else:
                    self.assertNotIn("human_review", a)
                    self.assertEqual(record["borderline_answers"], [])

    def test_a_nondefault_threshold_has_the_same_relative_band(self):
        for m, passed, flagged in [
            (0.749, False, False),
            (0.75, True, True),
            (0.849, True, True),
            (0.85, True, False),
        ]:
            with self.subTest(median=m):
                data, record, answers = self.runs(
                    {"checkable": (m, m, m)}, ("yes",) * 3, "--threshold", "0.8"
                )
                self.assertEqual(data["band"], {"lower": 0.75, "upper": 0.85})
                self.assertEqual(
                    (
                        record["pass"],
                        record["borderline"],
                        answers["checkable"]["borderline"],
                    ),
                    (passed, flagged, flagged),
                )

    def test_borderline_never_repairs_a_failing_verdict(self):
        _, record, answers = self.runs(
            {"checkable": (0.6, 0.6, 0.6)}, ("no", "no", "yes")
        )
        self.assertEqual(
            (record["pass"], record["borderline"], answers["checkable"]["borderline"]),
            (False, True, True),
        )
        self.assertEqual(record["low"], [])

    def test_one_borderline_and_one_below_band_answer_fail_and_still_flag(self):
        _, record, answers = self.runs(
            {"checkable": (0.58, 0.58, 0.58), "joined_by": (0.5, 0.5, 0.5)}
        )
        self.assertFalse(record["pass"])
        self.assertTrue(record["borderline"])
        self.assertEqual(
            (answers["checkable"]["borderline"], answers["joined_by"]["borderline"]),
            (True, False),
        )
        self.assertEqual([x["question"] for x in record["low"]], ["joined_by"])
        self.assertEqual(record["lowest"]["question"], "joined_by")

    def test_routing_and_diagnostic_medians_are_never_flagged(self):
        _, record, answers = self.runs(
            {
                "checkable": (0.9, 0.9, 0.9),
                "obligations": ((0.3, 0.3, 0.3), {"routing": True}),
                "d_term_kind": (0.3, 0.3, 0.3),
            }
        )
        self.assertEqual(
            (record["pass"], record["borderline"], record["borderline_answers"]),
            (True, False, []),
        )
        self.assertEqual(
            (answers["obligations"]["gating"], answers["obligations"]["borderline"]),
            (False, False),
        )
        self.assertNotIn("d_term_kind", answers)
        self.assertEqual(
            record["low"], []
        )  # a below-band routing median never fails the record
        self.assertEqual(record["lowest"]["question"], "checkable")

    def gate_one(self, answer):
        """Run the gate on three runs of one statement holding a passing ``checkable`` and ``answer``."""
        files = []
        for i in range(3):
            run = result("yes", {"checkable": ("yes", 0.9, {})})
            run["waves"][0]["reason"][0]["answers"].append(answer)
            files.append(self.write(f"v{i}.json", [run]))
        return self.run_gate(*files)

    def test_an_unusable_gating_confidence_is_a_typed_input_error(self):
        bad = {
            "nan": {"id": "joined_by", "choice": "yes", "confidence": float("nan")},
            "above 1": {"id": "joined_by", "choice": "yes", "confidence": 1.5},
            "below 0": {"id": "joined_by", "choice": "yes", "confidence": -0.1},
            "missing": {"id": "joined_by", "choice": "yes"},
            "non-numeric": {"id": "joined_by", "choice": "yes", "confidence": "high"},
            "no choice": {"id": "joined_by", "confidence": 0.9},
            "non-object": "joined_by=yes",
        }
        for name, answer in bad.items():
            with self.subTest(name):
                code, out, err = self.gate_one(answer)
                self.assertEqual(
                    (code, out["success"], out["data"], out["error"]["code"], err),
                    (2, False, None, "INPUT.RUN_MALFORMED", ""),
                )

    def test_diagnostic_and_routing_answers_are_not_range_checked(self):
        for answer in (
            {"id": "d_term_kind", "choice": "x", "confidence": float("nan")},
            {"id": "d_check_method", "choice": "x", "confidence": "high"},
            {"id": "obligations", "choice": "1", "confidence": 1.5, "routing": True},
        ):
            with self.subTest(answer["id"]):
                code, out, err = self.gate_one(answer)
                self.assertEqual((code, out["success"], err), (0, True, ""), out)
                self.assertTrue(out["data"]["records"][0]["pass"])

    def test_an_incomparable_record_is_not_repaired(self):
        files = [
            self.write(f"c{i}.json", [result("yes", {"checkable": ("yes", 0.6, {})})])
            for i in range(2)
        ]
        other = result("yes", {"checkable": ("yes", 0.6, {})})
        other["waves"][0]["reason"][0]["statement"]["text"] = "X MUST do B."
        files.append(self.write("c2.json", [other]))
        (record,) = self.gate(*files)["records"]
        self.assertEqual(
            (record["pass"], record["comparable"], record["borderline"]),
            (False, False, False),
        )

    def test_the_gate_exit_status_is_unchanged(self):
        code, out, _ = self.run_gate(
            *[
                self.write(
                    f"e{i}.json", [result("yes", {"checkable": ("yes", 0.549, {})})]
                )
                for i in range(3)
            ]
        )
        self.assertEqual((code, out["success"], out["data"]["failed"]), (0, True, 1))
        code, out, _ = self.run_gate(str(Path(self.d) / "missing.json"))
        self.assertEqual((code, out["success"]), (2, False))
