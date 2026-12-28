"""Rule rank and Raptor record IRI survive in stored rows; controlled loopback answers only."""

import unittest

import jev_support  # noqa: F401 - render the scripts
import jev_judge as jj
from test_graph_tree import ADR_TTL, BRANCH_TTL
from test_jev_judge import answer, write
from test_quality import INDEX, QualityCase, tree_answers

RECORD_IRI = f"{INDEX['metadata']['repository']}#ADR-T-0001"


class RuleRankAndRecordIri(QualityCase):
    def assert_recorded(self, rank, verdict):
        choices = (
            {} if rank == 2 else {"consequences": "missing", "alternatives": "none"}
        )
        out, run = self.live(
            "--adr",
            "ADR-T-0001",
            answers={"ADR-T-0001/wave-1": tree_answers("quality-adr.json", **choices)},
        )
        (result,) = out["data"]["results"]
        (row,) = run["results"]
        self.assertEqual(result["verdict"], verdict)
        self.assertEqual([w["rule_rank"] for w in row["detail"]["waves"]], [rank])
        self.assertEqual(
            (row["verdict"], row["detail"]["record_iri"]), (verdict, RECORD_IRI)
        )
        self.assertEqual(row["verdict"], result["verdict"])

    def test_a_passing_record_stores_the_default_rule_rank_and_its_iri(self):
        self.assert_recorded(2, "yes")

    def test_a_failing_record_stores_the_firing_rule_rank_and_its_iri(self):
        self.assert_recorded(1, "no")

    def test_a_missing_repository_keeps_the_unknown_repository_fallback(self):
        for metadata in ({}, {"repository": ""}):
            with self.subTest(metadata=metadata):
                self.index = write(self.d, "bare.json", {**INDEX, "metadata": metadata})
                _out, run = self.live(
                    "--adr",
                    "ADR-T-0001",
                    answers={"*": tree_answers("quality-adr.json")},
                )
                (row,) = run["results"]
                self.assertEqual(
                    row["detail"]["record_iri"], "urn:raptor:repo:unknown#ADR-T-0001"
                )


class NonConsecutiveRanks(QualityCase):
    """Stored rank is the tree's jj:rank, not its list position or IRI order."""

    def run_ttl(self, ttl, flag, record_id, answers):
        path = self.d / "tree.ttl"
        path.write_text(ttl)
        out, run = self.live(flag, record_id, "--questions", str(path), answers=answers)
        (result,) = out["data"]["results"]
        (row,) = run["results"]
        self.assertEqual(row["verdict"], result["verdict"])
        return result, [w["rule_rank"] for w in row["detail"]["waves"]]

    def test_a_verdict_rule_ranked_7_stores_rank_7(self):
        ttl = ADR_TTL.replace(
            "t:quality-adr:wave-1:rule-2 a jj:VerdictRule ;\n    jj:rank 2 ;",
            "t:quality-adr:wave-1:rule-2 a jj:VerdictRule ;\n    jj:rank 7 ;",
        )
        self.assertNotEqual(ttl, ADR_TTL)
        result, ranks = self.run_ttl(
            ttl,
            "--adr",
            "ADR-T-0001",
            {"ADR-T-0001/wave-1": tree_answers("quality-adr.json")},
        )
        self.assertEqual((result["verdict"], ranks), ("yes", [7]))

    def test_a_branch_rule_ranked_7_stores_rank_7(self):
        ttl = BRANCH_TTL.replace(
            "t:b:wave-1:r2 a jj:BranchRule ; jj:rank 2",
            "t:b:wave-1:r2 a jj:BranchRule ; jj:rank 7",
        )
        self.assertNotEqual(ttl, BRANCH_TTL)
        answers = {
            "*": {"size": answer("small", p=0.9, options=["small", "big", "huge"])}
        }
        result, ranks = self.run_ttl(ttl, "--req", "REQ-T-0001", answers)
        self.assertEqual(
            (result["verdict"], result["path"], ranks), ("yes", ["wave-1", "done"], [7])
        )


class RecordIriFormat(unittest.TestCase):
    def test_record_iri_error_keeps_the_format_without_the_removed_module_hint(self):
        with self.assertRaises(ValueError) as raised:
            jj._record_iri_text("not-a-record-iri")
        self.assertEqual(
            str(raised.exception),
            "must be a Raptor record IRI, <repository URN>#<record id>",
        )


if __name__ == "__main__":
    unittest.main()
