"""Preserve installed tree/definition behavior while retiring unused run triples."""

import json
from pathlib import Path
import unittest

from rdflib import Graph, Namespace
from rdflib.collection import Collection
from rdflib.namespace import OWL, RDF, RDFS

from jev_support import SKILL
import jev_judge as jj
from ports_removal_support import preservation_snapshot, snapshot_hashes


class PortsRemoval(unittest.TestCase):
    def test_every_shipped_tree_and_definition_keeps_its_compilation_and_digests(self):
        baseline = json.loads(
            (Path(__file__).parent / "fixtures/ports-removal-baseline.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(
            baseline.pop("base_commit"), "9ae55032cf50d50289a8e775d4402e0969b3a16a"
        )
        self.assertEqual(snapshot_hashes(preservation_snapshot()), baseline)

    def test_run_vocabulary_is_removed_and_shared_domains_are_preserved(self):
        graph = Graph().parse(SKILL / "assets/ontology/judge-jev.ttl", format="turtle")
        jj_vocab = Namespace("urn:judge-jev:ontology#")
        removed = (
            "Run",
            "WaveRun",
            "Answer",
            "OptionProbability",
            "tree",
            "treeDigest",
            "inRun",
            "requestId",
            "statement",
            "fired",
            "ofWaveRun",
            "toQuestion",
            "chose",
            "confidence",
            "probability",
            "p",
            "verdictValue",
            "carriedDefinition",
        )
        for name in removed:
            with self.subTest(term=name):
                self.assertFalse(any(jj_vocab[name] in triple for triple in graph))
        for name in (
            "Tree",
            "Node",
            "Wave",
            "Leaf",
            "Question",
            "Option",
            "Rule",
            "BranchRule",
            "VerdictRule",
            "Condition",
            "Definition",
            "Attachment",
        ):
            self.assertIn((jj_vocab[name], RDF.type, OWL.Class), graph)
        expected = {
            "node": {"Tree"},
            "option": {"Question"},
            "record": {"Attachment"},
            "id": {"Tree", "Node", "Question"},
            "rank": {"Question", "Rule", "Option"},
            "verdict": {"Leaf", "VerdictRule"},
        }
        for name, domains in expected.items():
            with self.subTest(property=name):
                domain = graph.value(jj_vocab[name], RDFS.domain)
                union = graph.value(domain, OWL.unionOf)
                actual = (
                    set(Collection(graph, union)) if union is not None else {domain}
                )
                self.assertEqual(actual, {jj_vocab[value] for value in domains})

    def test_record_iri_error_keeps_the_format_without_the_removed_module_hint(self):
        with self.assertRaises(ValueError) as raised:
            jj._record_iri_text("not-a-record-iri")
        self.assertEqual(
            str(raised.exception),
            "must be a Raptor record IRI, <repository URN>#<record id>",
        )


if __name__ == "__main__":
    unittest.main()
