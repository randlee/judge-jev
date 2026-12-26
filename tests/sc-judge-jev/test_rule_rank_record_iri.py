"""The rule that decides a verdict is recorded with its rank, and the record by its Raptor IRI, in the tables and in the triples.

Jev is never called: every answer comes from a loopback provider. Each stored wave carries ``rule_rank`` (the rank of
the rule that fired, the tree's ``jj:rank``) and each row its ``record_iri``; the run triples rebuilt from the tables
(``check_projection`` compares them with the in-memory ones) carry that IRI as ``jj:record`` and the fired rule's ``jj:rank``.
"""

import unittest

import pyoxigraph as ox

import jev_support  # noqa: F401 - renders the scripts and puts them on sys.path
import jev_graph  # noqa: E402
import jev_judge as jj  # noqa: E402
import jev_runs  # noqa: E402
import jev_store  # noqa: E402
from test_graph_runs import REPOSITORY, RunCase, jn  # noqa: E402
from test_graph_tree import ADR_TTL, BRANCH_TTL  # noqa: E402
from test_jev_judge import answer  # noqa: E402
from test_quality import tree_answers  # noqa: E402

RECORD_IRI = f"{REPOSITORY}#ADR-T-0001"
XSD_INTEGER = ox.NamedNode("http://www.w3.org/2001/XMLSchema#integer")


class RuleRankAndRecordIri(RunCase):
    def run_case(self, **choices):
        answers = {"ADR-T-0001/wave-1": tree_answers("quality-adr.json", **choices)}
        run_iri, store, result = self.check_projection(
            "adr", "--adr", "ADR-T-0001", answers
        )
        (row,) = jev_store.read_run(
            run_iri.removeprefix("urn:judge-jev:run:").removesuffix(":ADR-T-0001")
        ).value["results"]
        return run_iri, store, result, row

    def assert_recorded(self, rank, verdict):
        run_iri, store, result, row = self.run_case(
            **({} if rank == 2 else {"consequences": "missing", "alternatives": "none"})
        )
        self.assertEqual(result["verdict"], verdict)
        self.assertEqual([w["rule_rank"] for w in row["detail"]["waves"]], [rank])
        self.assertEqual(
            (row["verdict"], row["detail"]["record_iri"]), (verdict, RECORD_IRI)
        )
        run_node = ox.NamedNode(run_iri)
        self.assertEqual(
            [q.object for q in store.quads_for_pattern(run_node, jn("record"), None)],
            [ox.NamedNode(RECORD_IRI)],
        )
        (wave_run,) = [
            q.subject for q in store.quads_for_pattern(None, jn("inRun"), run_node)
        ]
        (fired,) = [
            q.object for q in store.quads_for_pattern(wave_run, jn("fired"), None)
        ]
        self.assertTrue(fired.value.endswith(f":rule-{rank}"), fired.value)
        self.assertEqual(
            [q.object for q in store.quads_for_pattern(fired, jn("rank"), None)],
            [ox.Literal(str(rank), datatype=XSD_INTEGER)],
        )

    def test_a_passing_record_stores_the_default_rule_rank_and_its_iri(self):
        self.assert_recorded(2, "yes")

    def test_a_failing_record_stores_the_firing_rule_rank_and_its_iri(self):
        self.assert_recorded(1, "no")


class NonConsecutiveRanks(RunCase):
    """The SHACL shapes require rule ranks to be unique, not consecutive: with ranks 1 and 7, the second rule's rank is 7,
    not its position 2, in the tables and in the run triples."""

    def run_ttl(self, ttl, flag, record_id, answers):
        path = self.d / "tree.ttl"
        path.write_bytes(ttl.encode("utf-8"))
        result, lines, run = self.run_quality(
            flag, record_id, answers, "--questions", str(path)
        )
        tree = jev_graph.load_tree(str(path)).value
        built = jev_runs.run_triples(tree, run, lines, result)
        self.assertEqual(jev_runs.rebuild_run(run["name"], tree), jj.Ok(built))
        store = ox.Store()
        store.extend(list(tree.store) + built)
        (row,) = jev_store.read_run(run["name"]).value["results"]
        return result, [w["rule_rank"] for w in row["detail"]["waves"]], store

    def assert_fired(self, store, rule_iri, rank):
        (fired,) = {q.object for q in store.quads_for_pattern(None, jn("fired"), None)}
        self.assertEqual(fired, ox.NamedNode(rule_iri))
        self.assertEqual(
            [q.object for q in store.quads_for_pattern(fired, jn("rank"), None)],
            [ox.Literal(str(rank), datatype=XSD_INTEGER)],
        )

    def test_a_verdict_rule_ranked_7_stores_rank_7(self):
        ttl = ADR_TTL.replace(
            "t:quality-adr:wave-1:rule-2 a jj:VerdictRule ;\n    jj:rank 2 ;",
            "t:quality-adr:wave-1:rule-2 a jj:VerdictRule ;\n    jj:rank 7 ;",
        )
        self.assertNotEqual(ttl, ADR_TTL)
        answers = {"ADR-T-0001/wave-1": tree_answers("quality-adr.json")}
        result, ranks, store = self.run_ttl(ttl, "--adr", "ADR-T-0001", answers)
        self.assertEqual(result["verdict"], "yes")
        self.assertEqual(ranks, [7])
        self.assert_fired(store, "urn:judge-jev:tree:quality-adr:wave-1:rule-2", 7)

    def test_a_branch_rule_ranked_7_stores_rank_7(self):
        ttl = BRANCH_TTL.replace(
            "t:b:wave-1:r2 a jj:BranchRule ; jj:rank 2",
            "t:b:wave-1:r2 a jj:BranchRule ; jj:rank 7",
        )
        self.assertNotEqual(ttl, BRANCH_TTL)
        answers = {
            "*": {"size": answer("small", p=0.9, options=["small", "big", "huge"])}
        }
        result, ranks, store = self.run_ttl(ttl, "--req", "REQ-T-0001", answers)
        self.assertEqual(
            (result["verdict"], result["path"]), ("yes", ["wave-1", "done"])
        )
        self.assertEqual(ranks, [7])
        self.assert_fired(store, "urn:judge-jev:tree:b:wave-1:r2", 7)


if __name__ == "__main__":
    unittest.main()
