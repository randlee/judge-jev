"""Offline preservation evidence for the ports/run-vocabulary removal."""

import hashlib
import json
import tempfile
from pathlib import Path

import pyoxigraph as ox

from jev_support import SKILL
import jev_definitions
import jev_graph
import jev_judge as jj
from test_quality import INDEX


def digest(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def canonical_digest(tree):
    dataset = ox.Dataset(
        tree.store.quads_for_pattern(None, None, None, ox.DefaultGraph())
    )
    dataset.canonicalize(ox.CanonicalizationAlgorithm.RDFC_1_0)
    lines = sorted(
        ox.serialize(dataset, format=ox.RdfFormat.N_QUADS).decode().splitlines()
    )
    return hashlib.sha256(("\n".join(lines) + "\n").encode()).hexdigest()


DEFINITIONS = {
    "legacy.definitions.ttl": """@prefix jj: <urn:judge-jev:ontology#> .
<urn:test:definition:legacy> a jj:Definition ; jj:term "fast" ; jj:text "Within five seconds." ; jj:source "docs/r.md" ; jj:attachedTo <urn:test:attachment:legacy> .
<urn:test:attachment:legacy> a jj:Attachment ; jj:record <urn:raptor:repo:test#REQ-T-0001> .
""",
    "forward.definitions.ttl": """@prefix jj: <urn:judge-jev:ontology#> .
<urn:test:definition:forward> a jj:Definition ; jj:term "stored" ; jj:text "Written to the session database." ; jj:source "docs/storage.md" .
<urn:test:attachment:forward> a jj:Attachment ; jj:definition <urn:test:definition:forward> ; jj:record <urn:raptor:repo:test#ADR-T-0001> ; jj:location "src/store.py::save" .
""",
}


def preservation_snapshot():
    result = {"trees": {}, "definitions": {}, "shipped_definition_files": []}
    carried = (
        jev_definitions.Definition(
            "urn:test:definition:carried", "fast", "Within five seconds.", "docs/r.md"
        ),
    )
    records = {
        "req": INDEX["requirements"][0],
        "nfr": INDEX["requirements"][2],
        "adr": INDEX["decisions"][0],
    }
    for path in sorted((SKILL / "assets/questions").iterdir()):
        if path.suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or not {"nodes", "start"} <= data.keys():
                continue
            graph, converted = None, data
        elif path.suffix == ".ttl":
            graph = jev_graph.load_tree(path)
            assert graph.ok, graph
            assert jev_graph.validate_tree(graph.value).ok
            converted = jev_graph.tree_to_quality_json(graph.value)
        else:
            continue
        kind = converted["kind"]
        loaded = jj.load_quality_tree(kind, str(path))
        assert loaded.ok, loaded
        tree = loaded.value
        requests = {}
        for node_id, node in tree.nodes.items():
            if isinstance(node, jj.Leaf):
                continue
            for definitions in ((), carried):
                for matched in (None, {1}) if node.only_matched else (None,):
                    built = jj.wave_lines(records[kind], node_id, node, definitions)
                    assert built.ok, built
                    lines, statements = built.value
                    if node.only_matched and matched is not None:
                        lines = [
                            line
                            for line, statement in zip(lines, statements)
                            if statement["index"] in matched
                        ]
                    bodies = []
                    for number, line in enumerate(lines, 1):
                        jobs = jj.batch_jobs(
                            line, number, jj.quality_settings(True), {}
                        )
                        assert jobs.ok, jobs
                        bodies.extend(job.body for job in jobs.value)
                    requests[
                        f"{node_id}/definitions={bool(definitions)}/matched={matched is not None}"
                    ] = bodies
        entry = {"tree": converted, "content_digest": tree.sha256, "requests": requests}
        if graph is not None:
            entry["canonical_digest"] = canonical_digest(graph.value)
        result["trees"][path.name] = entry

    shipped = [
        p
        for p in (SKILL / "assets").rglob("*.ttl")
        if jev_definitions.is_definitions_file(p.name)
    ]
    result["shipped_definition_files"] = [
        str(p.relative_to(SKILL)) for p in sorted(shipped)
    ]
    with tempfile.TemporaryDirectory() as directory:
        files = [(p.name, p.read_text(encoding="utf-8")) for p in shipped] + list(
            DEFINITIONS.items()
        )
        for name, text in files:
            path = Path(directory) / name
            path.write_text(text, encoding="utf-8")
            loaded = jev_graph.load_definitions(path)
            assert loaded.ok, loaded
            checked = jev_graph.validate_definitions(loaded.value)
            assert checked.ok, checked
            result["definitions"][name] = {
                "rows": jev_graph.definition_rows(loaded.value),
                "attachments": jev_graph.attachment_rows(loaded.value),
                "content_digest": jj.content_sha256(text),
            }
    return result


def snapshot_hashes(snapshot):
    return {
        **{
            group: {name: digest(value) for name, value in snapshot[group].items()}
            for group in ("trees", "definitions")
        },
        "shipped_definition_files": snapshot["shipped_definition_files"],
    }
