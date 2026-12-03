"""The implements check (REQ-JEV-0228..0231): replayed close-hook fixtures, the Mermaid subset, statement selection, the
yes/no answer contract, the per-item gate and preflight. No live model: every answer comes from a fixed map keyed by
item identity and run, and a sentinel fails any live call. sitr runs for real on fixed source files."""

import contextlib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from jev_support import SKILL
import jev_implements as ji
import jev_judge as jj
from test_jev_judge import run_cli, write

FIXTURES = Path(__file__).parent / "fixtures" / "implements"
INDEX = json.loads((FIXTURES / "index.json").read_text(encoding="utf-8"))
RECORDS = {r["id"]: r for r in INDEX["requirements"] + INDEX["decisions"]}
ADR = "ADR-ABD-0003"
REQS = [f"REQ-ABD-00{n:02d}" for n in range(9, 18)]
QUERY = "(function_definition) @fn"
QUESTIONS = json.loads(
    (SKILL / "assets" / "questions" / "implements.json").read_text(encoding="utf-8")
)["questions"]
# ADR-ABD-0003's ten edges, in order: (source id, source text, target id, target text)
EDGES = [
    (
        "req",
        "Typed request, this phase's dev/fix bead",
        "match",
        "Match task_op.outcome",
    ),
    ("match", "Match task_op.outcome", "completed", "completed"),
    ("match", "Match task_op.outcome", "returned", "refused | cancelled"),
    ("completed", "completed", "evidence", "Evidence decodes?<br/>Typed, git sha"),
    (
        "evidence",
        "Evidence decodes?<br/>Typed, git sha",
        "plugin",
        "Plugin verifies<br/>lite: + stack evidence",
    ),
    (
        "plugin",
        "Plugin verifies<br/>lite: + stack evidence",
        "closed",
        "Bead closed?<br/>No: reject, remedy",
    ),
    (
        "closed",
        "Bead closed?<br/>No: reject, remedy",
        "inbox",
        "Inbox clear?<br/>No: reject, nag",
    ),
    ("inbox", "Inbox clear?<br/>No: reject, nag", "accept1", "Accept"),
    (
        "returned",
        "refused | cancelled",
        "claim",
        "Caller still holds claim?<br/>Yes: reject, set bead open",
    ),
    (
        "claim",
        "Caller still holds claim?<br/>Yes: reject, set bead open",
        "accept2",
        "Accept<br/>Assignee kept; lead may reassign",
    ),
]
INBOX_EDGE = f"{ADR}.m1.e7"


def require_sitr(test):
    if importlib.util.find_spec("sc_agent.sitr") is None:
        if os.environ.get("JUDGE_JEV_REQUIRE_SITR") == "1":
            test.fail(
                "JUDGE_JEV_REQUIRE_SITR=1 but the sc-decidr wheel is not installed"
            )
        test.skipTest(
            "sc-decidr wheel (sitr) is not installed in this test environment"
        )


def sources(*paths):
    return tuple(
        ji.Source(p, (FIXTURES / p).read_text(encoding="utf-8")) for p in paths
    )


def pointers(ids, paths=("code/hook.py", "code/profile.py"), query=QUERY):
    return {
        rid: ji.CodePointer(rid, "python", query, sources(*paths), origin=f"test#{rid}")
        for rid in ids
    }


def selected(*ids):
    return [ji.Selected(rid.split("-")[0].lower(), RECORDS[rid]) for rid in ids]


def captures(path, *spans):
    """Expected captures of ``path``: (start line, end line) pairs, text cut from the file by line."""
    lines = (FIXTURES / path).read_text(encoding="utf-8").split("\n")
    out = []
    for start, end in spans:
        text = "\n".join(lines[start - 1 : end]).strip()
        out.append((path, start, end, text))
    return out


FULL_CODE = captures("code/hook.py", (8, 11), (14, 48), (51, 52), (56, 57)) + captures(
    "code/profile.py", (7, 8)
)
MISSING_CODE = captures(
    "code-missing-inbox/hook.py", (8, 11), (14, 42), (45, 46), (50, 51)
) + captures("code/profile.py", (7, 8))


class Recorder:
    """The answer provider: a fixed map keyed by request id (item and run), with every request recorded."""

    def __init__(self, answers):
        self.provide = jj.implements_fixture_provider(answers)
        self.requests = {}

    def __call__(self, request_id, body):
        self.requests[request_id] = body
        return self.provide(request_id, body)


@contextlib.contextmanager
def no_live_model():
    """Any live request fails the test."""
    boom = AssertionError("the implements replay reached a live model call")
    with contextlib.ExitStack() as stack:
        stack.enter_context(
            mock.patch.object(jj.decidr_client, "call_result", side_effect=boom)
        )
        stack.enter_context(
            mock.patch.object(jj.decidr_client, "call_batch_results", side_effect=boom)
        )
        stack.enter_context(
            mock.patch.object(jj.decidr_client, "remote_preflight", side_effect=boom)
        )
        yield


def load_answers(name):
    return json.loads((FIXTURES / "answers" / name).read_text(encoding="utf-8"))


def code_of(body):
    return [
        (c["path"], c["start_line"], c["end_line"], c["text"])
        for c in body["state"]["code"]
    ]


class ImplementationReplay(unittest.TestCase):
    def setUp(self):
        require_sitr(self)

    def test_fixture_set_is_the_pinned_capture(self):
        source = json.loads((FIXTURES / "SOURCE.json").read_text(encoding="utf-8"))
        self.assertEqual(source["commit"], "e67952b9f6fec44eca24e675877c833b5cfddd2e")
        for path, digest in source["sha256"].items():
            data = (FIXTURES / path).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest, path)
        adr = (FIXTURES / "atm-bd" / "ADR-ABD-0003.md").read_text(encoding="utf-8")
        decision = adr.split("### Decision\n\n", 1)[1].split("\n\n### Rationale", 1)[0]
        self.assertEqual(RECORDS[ADR]["decision"]["text"], decision)

    def test_close_hook_items(self):
        answers = load_answers("close-hook.json")
        provider = Recorder(answers)
        ids = [ADR, *REQS]
        with no_live_model():
            got = ji.check(
                selected(*ids), pointers(ids), QUESTIONS, provider, pointer_hint="test"
            )
        self.assertTrue(got.ok, got)
        data = got.value
        items = {item["id"]: item for item in data["items"]}
        statements = [f"{ADR}.s{i}" for i in range(1, 10)] + [
            f"{rid}.s{i}"
            for rid in REQS
            for i in range(
                1, len(RECORDS[rid]["requirement_statement"]["statements"]) + 1
            )
        ]
        edges = [f"{ADR}.m1.e{i}" for i in range(1, 11)]
        self.assertEqual(sorted(items), sorted(statements + edges))
        self.assertEqual(len(statements), 9 + 15)
        # every request was answered from the map: exactly one per item per run, none extra
        self.assertEqual(set(provider.requests), set(answers))
        for request_id, body in provider.requests.items():
            item_id = request_id.rsplit("/r", 1)[0]
            question = "implements" if ".m1.e" in item_id else "meets"
            self.assertEqual(body["model"], jj.DEFAULT_MODEL)
            self.assertEqual(body["questions"], {question: QUESTIONS[question]})
            self.assertEqual(code_of(body), FULL_CODE)
            self.assertEqual(body["state"]["record"], RECORDS[item_id.split(".")[0]])
        for n, (source, source_text, target, target_text) in enumerate(EDGES, 1):
            body = provider.requests[f"{ADR}.m1.e{n}/r1"]
            self.assertEqual(
                set(body["state"]), {"record", "flowchart", "edge", "code"}
            )
            edge = body["state"]["edge"]
            self.assertEqual(edge["source"], {"id": source, "text": source_text})
            self.assertEqual(edge["target"], {"id": target, "text": target_text})
            self.assertIsNone(edge["label"])
            self.assertIn(edge["text"], body["state"]["flowchart"])
            self.assertTrue(body["state"]["flowchart"].startswith("flowchart TD"))
        statement = provider.requests["REQ-ABD-0013.s1/r2"]["state"]
        self.assertEqual(set(statement), {"record", "statement", "code"})
        self.assertEqual(
            statement["statement"],
            {
                "location": "requirement_statement.statements[1]",
                "modal": "Must",
                "text": "When the bead of a completed close is not closed, the dev/fix close handler MUST answer refused with BEAD_NOT_CLOSED.",
            },
        )
        # per-item verdicts and medians: statements yes 0.9/0.7/0.8, edges yes 0.95/0.9/0.85, one split item
        for item_id in statements:
            item = items[item_id]
            if item_id == "REQ-ABD-0015.s2":
                self.assertEqual(
                    [r["verdict"] for r in item["runs"]], ["yes", "no", "yes"]
                )
                self.assertEqual((item["choice"], item["median"]), ("yes", 0.65))
            else:
                self.assertEqual(
                    [(r["verdict"], r["confidence"]) for r in item["runs"]],
                    [("yes", 0.9), ("yes", 0.7), ("yes", 0.8)],
                )
                self.assertEqual((item["choice"], item["median"]), ("yes", 0.8))
            self.assertTrue(item["pass"], item_id)
        for item_id in edges:
            self.assertEqual(
                (items[item_id]["choice"], items[item_id]["median"]), ("yes", 0.9)
            )
            self.assertTrue(items[item_id]["pass"])
            self.assertEqual(
                [c["path"] for c in items[item_id]["code"]],
                ["code/hook.py"] * 4 + ["code/profile.py"],
            )
        self.assertTrue(data["pass"])
        self.assertEqual(data["failed"], [])
        self.assertEqual(data["threshold"], 0.6)
        self.assertTrue(all(record["pass"] for record in data["records"]))

    def test_missing_inbox_edge(self):
        provider = Recorder(load_answers("missing-inbox.json"))
        paths = ("code-missing-inbox/hook.py", "code/profile.py")
        with no_live_model():
            got = ji.check(
                selected(ADR),
                pointers([ADR], paths),
                QUESTIONS,
                provider,
                pointer_hint="test",
            )
        self.assertTrue(got.ok, got)
        data = got.value
        inbox_request = provider.requests[f"{INBOX_EDGE}/r1"]
        self.assertEqual(code_of(inbox_request), MISSING_CODE)
        self.assertNotIn("INBOX_NOT_CLEAR", json.dumps(inbox_request["state"]["code"]))
        self.assertEqual(inbox_request["state"]["edge"]["source"]["id"], "closed")
        self.assertEqual(inbox_request["state"]["edge"]["target"]["id"], "inbox")
        edges = [item for item in data["items"] if item["kind"] == "edge"]
        self.assertEqual(len(edges), 10)
        self.assertEqual([e["id"] for e in edges if not e["pass"]], [INBOX_EDGE])
        inbox = next(e for e in edges if e["id"] == INBOX_EDGE)
        self.assertEqual((inbox["choice"], inbox["median"]), ("no", 0.95))
        self.assertEqual([f["id"] for f in data["failed"]], [INBOX_EDGE])
        self.assertFalse(data["records"][0]["pass"])
        self.assertEqual(data["records"][0]["failed"], [INBOX_EDGE])
        self.assertFalse(data["pass"])

    def test_missing_answer_fails(self):
        answers = load_answers("missing-inbox.json")
        del answers[f"{INBOX_EDGE}/r2"]
        with no_live_model():
            got = ji.check(
                selected(ADR),
                pointers([ADR], ("code-missing-inbox/hook.py", "code/profile.py")),
                QUESTIONS,
                Recorder(answers),
                pointer_hint="test",
            )
        self.assertFalse(got.ok)
        self.assertEqual(got.error.code, "FIXTURE.MISSING")
        self.assertIn(f"{INBOX_EDGE}/r2", got.error.message)

    def _refused(self, chosen, given):
        calls = []

        def provider(request_id, body):
            calls.append(request_id)
            return jj.Ok({})

        with no_live_model():
            got = ji.check(
                chosen, given, QUESTIONS, provider, pointer_hint="pointers.json"
            )
        self.assertFalse(got.ok)
        self.assertEqual(calls, [])
        return got.error

    def test_no_pointer_makes_no_request(self):
        error = self._refused(selected(REQS[0], ADR), pointers([REQS[0]]))
        self.assertEqual(error.code, "INPUT.MISSING")
        self.assertIn(ADR, error.message)
        self.assertIn("pointers.json", error.message)
        self.assertTrue(error.action)

    def test_no_match_makes_no_request(self):
        given = {
            **pointers([REQS[0]]),
            **pointers(
                [ADR],
                query='(class_definition name: (identifier) @n (#eq? @n "Nowhere"))',
            ),
        }
        error = self._refused(selected(REQS[0], ADR), given)
        self.assertEqual(error.code, "IMPLEMENTS.NO_MATCH")
        self.assertIn(ADR, error.message)
        self.assertEqual(error.data["paths"], ["code/hook.py", "code/profile.py"])
        self.assertEqual(error.data["pointer"], f"test#{ADR}")
        self.assertTrue(error.action)

    def test_unsupported_diagram_makes_no_request(self):
        record = json.loads(json.dumps(RECORDS[ADR]))
        record["decision"]["text"] = record["decision"]["text"].replace(
            "  match --> completed", "  match --- completed"
        )
        error = self._refused(
            [ji.Selected("req", RECORDS[REQS[0]]), ji.Selected("adr", record)],
            pointers([REQS[0], ADR]),
        )
        self.assertEqual(error.code, "INPUT.MALFORMED")
        self.assertEqual(
            (error.data["record"], error.data["block"], error.data["line"]), (ADR, 1, 6)
        )
        self.assertIn("match --- completed", error.message)

    def test_invalid_query_makes_no_request(self):
        error = self._refused(selected(REQS[0]), pointers([REQS[0]], query="((("))
        self.assertEqual(error.code, "INPUT.MALFORMED")

    def test_two_files_reach_the_request(self):
        provider = Recorder(load_answers("close-hook.json"))
        with no_live_model():
            got = ji.check(
                selected(REQS[3]),
                pointers([REQS[3]]),
                QUESTIONS,
                provider,
                pointer_hint="t",
            )
        self.assertTrue(got.ok, got)
        paths = {c[0] for c in code_of(provider.requests["REQ-ABD-0012.s2/r1"])}
        self.assertEqual(paths, {"code/hook.py", "code/profile.py"})


class Cli(unittest.TestCase):
    def setUp(self):
        require_sitr(self)

    def _pointers(self, d, paths=("code/hook.py", "code/profile.py")):
        return write(
            d,
            "pointers.json",
            {ADR: {"language": "python", "query": QUERY, "sources": list(paths)}},
        )

    def test_replay_through_the_cli(self):
        with tempfile.TemporaryDirectory() as d, no_live_model():
            code, out = run_cli(
                [
                    "implements",
                    "--adr",
                    ADR,
                    "--index",
                    str(FIXTURES / "index.json"),
                    "--pointers",
                    self._pointers(
                        d, ("code-missing-inbox/hook.py", "code/profile.py")
                    ),
                    "--repository-root",
                    str(FIXTURES),
                    "--answers-file",
                    str(FIXTURES / "answers" / "missing-inbox.json"),
                    "--run-name",
                    "implements-test",
                ]
            )
        self.assertEqual(code, 0, out)
        self.assertTrue(out["success"])
        self.assertFalse(out["data"]["pass"])
        self.assertEqual([f["id"] for f in out["data"]["failed"]], [INBOX_EDGE])

    def test_dry_run_calls_nothing(self):
        with tempfile.TemporaryDirectory() as d, no_live_model():
            code, out = run_cli(
                [
                    "implements",
                    "--adr",
                    ADR,
                    "--index",
                    str(FIXTURES / "index.json"),
                    "--pointers",
                    self._pointers(d),
                    "--repository-root",
                    str(FIXTURES),
                    "--dry-run",
                ]
            )
        self.assertEqual(code, 0, out)
        self.assertEqual(out["data"]["items"], 19)
        self.assertEqual(out["data"]["runs"], 3)

    def test_no_pointers_is_input_missing(self):
        with no_live_model():
            code, out = run_cli(
                [
                    "implements",
                    "--req",
                    REQS[0],
                    "--index",
                    str(FIXTURES / "index.json"),
                    "--dry-run",
                ]
            )
        self.assertEqual(code, 2)
        self.assertEqual(out["error"]["code"], "INPUT.MISSING")

    def test_unsafe_source_path(self):
        with tempfile.TemporaryDirectory() as d:
            for bad in ("../x.py", "/etc/passwd"):
                code, out = run_cli(
                    [
                        "implements",
                        "--adr",
                        ADR,
                        "--index",
                        str(FIXTURES / "index.json"),
                        "--pointers",
                        self._pointers(d, (bad,)),
                        "--repository-root",
                        str(FIXTURES),
                        "--dry-run",
                    ]
                )
                self.assertEqual(
                    (code, out["error"]["code"]), (2, "INPUT.MALFORMED"), bad
                )

    def test_unreadable_source(self):
        with tempfile.TemporaryDirectory() as d:
            code, out = run_cli(
                [
                    "implements",
                    "--adr",
                    ADR,
                    "--index",
                    str(FIXTURES / "index.json"),
                    "--pointers",
                    self._pointers(d, ("code/gone.py",)),
                    "--repository-root",
                    str(FIXTURES),
                    "--dry-run",
                ]
            )
        self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MISSING"))

    def test_runs_must_be_three(self):
        code, out = run_cli(
            [
                "implements",
                "--adr",
                ADR,
                "--index",
                str(FIXTURES / "index.json"),
                "--runs",
                "2",
                "--dry-run",
            ]
        )
        self.assertEqual((code, out["error"]["code"]), (2, "VALIDATION.INPUT"))

    def test_doctor_accepts_the_shipped_question_set(self):
        path = str(SKILL / "assets" / "questions" / "implements.json")
        parsed = jj.implements_questions(
            json.loads(Path(path).read_text(encoding="utf-8")), path
        )
        self.assertTrue(parsed.ok)
        bad = {
            "schema": "judge-jev/implements-questions/1",
            "version": 1,
            "questions": {
                "meets": {
                    "type": "choice",
                    "instructions": "x",
                    "criteria": {"yes": "Y", "maybe": "M"},
                }
            },
        }
        self.assertFalse(jj.implements_questions(bad, "bad").ok)


def flowchart(*lines):
    return ji.parse_flowchart(
        "ADR-X-0001", 1, 1, [(n, text) for n, text in enumerate(lines, 2)]
    )


class MermaidSubset(unittest.TestCase):
    def test_close_hook_has_ten_edges(self):
        charts = ji.select_flowcharts(ji.Selected("adr", RECORDS[ADR]))
        self.assertTrue(charts.ok)
        (chart,) = charts.value
        self.assertEqual(
            [(e.source, e.target) for e in chart.edges],
            [(s, t) for s, _st, t, _tt in EDGES],
        )
        self.assertIn("future", chart.nodes)  # declared, unconnected: ignored
        self.assertNotIn(
            "future", {n for e in chart.edges for n in (e.source, e.target)}
        )

    def test_label_reaches_the_edge_request(self):
        parsed = flowchart(
            "flowchart LR", 'a["Start"] -->|on retry| b["Stop"]', "b --> a"
        )
        self.assertTrue(parsed.ok)
        record = {"id": "ADR-X-0001", "decision": {"text": "x"}}
        items = ji._items(ji.Selected("adr", record), [], [parsed.value], [])
        body = ji.request_body(items[0], QUESTIONS, "jev-latest")
        self.assertEqual(body["state"]["edge"]["label"], "on retry")
        self.assertEqual(body["state"]["edge"]["source"], {"id": "a", "text": "Start"})
        self.assertEqual(body["questions"], {"implements": QUESTIONS["implements"]})
        self.assertIsNone(items[1].state["edge"]["label"])

    def test_accepted_forms(self):
        for header in (
            "flowchart TD",
            "flowchart TB",
            "flowchart BT",
            "flowchart LR",
            "flowchart RL",
        ):
            parsed = flowchart(
                "%% a comment",
                header,
                "",
                'x["X, (punct)<br/>more"]',
                "x --> y",
                'y["Y"]',
                "style x fill:#fff",
                "x --> y",
            )
            self.assertTrue(parsed.ok, header)
            self.assertEqual(len(parsed.value.edges), 2)  # duplicates stay separate
            self.assertEqual([e.ordinal for e in parsed.value.edges], [1, 2])

    def test_refused_forms(self):
        decl = 'a["A"]'
        cases = {
            "graph header": ("graph TD", "a --> b"),
            "sequence diagram": ("sequenceDiagram", "A->>B: hi"),
            "subgraph": ("flowchart TD", "subgraph s", "a --> b", "end"),
            "chained": ("flowchart TD", "a --> b --> c"),
            "grouped": ("flowchart TD", "a & b --> c"),
            "dotted arrow": ("flowchart TD", "a -.-> b"),
            "thick arrow": ("flowchart TD", "a ==> b"),
            "open link": ("flowchart TD", "a --- b"),
            "edge id": ("flowchart TD", "a e1@--> b"),
            "click": ("flowchart TD", "a --> b", "click a callback"),
            "class": ("flowchart TD", "a --> b", "class a hot"),
            "classDef": ("flowchart TD", "a --> b", "classDef hot fill:#f00"),
            "init": ("%%{init: {}}%%", "flowchart TD", "a --> b"),
            "unquoted shape": ("flowchart TD", "a[A] --> b"),
            "round shape": ("flowchart TD", 'a("A") --> b'),
            "two statements": ("flowchart TD", "a --> b; b --> a"),
            "empty label": ("flowchart TD", "a -->|| b"),
            "unknown endpoint": ("flowchart TD", decl, "a --> nowhere"),
            "conflicting": ("flowchart TD", decl, 'a["Other"]', 'b["B"]', "a --> b"),
            "no edges": ("flowchart TD", decl),
            "style unknown": (
                "flowchart TD",
                decl,
                'b["B"]',
                "a --> b",
                "style z fill:#fff",
            ),
            "style empty": ("flowchart TD", decl, 'b["B"]', "a --> b", "style a"),
        }
        for name, lines in cases.items():
            if name not in (
                "unknown endpoint",
                "conflicting",
                "no edges",
                "style unknown",
                "style empty",
                "init",
            ):
                lines = (lines[0], decl, 'b["B"]', 'c["C"]', *lines[1:])
            parsed = flowchart(*lines)
            self.assertFalse(parsed.ok, name)
            self.assertEqual(parsed.error.code, "INPUT.MALFORMED", name)
            self.assertEqual(parsed.error.data["record"], "ADR-X-0001")
            self.assertEqual(parsed.error.data["block"], 1)
            self.assertIn("line", parsed.error.data)

    def test_adr_without_mermaid_has_no_edges(self):
        record = {
            "id": "ADR-X-0001",
            "decision": {"text": "Use SQLite.\n\n- One file."},
        }
        self.assertEqual(ji.select_flowcharts(ji.Selected("adr", record)).value, [])

    def test_non_flowchart_block_is_refused(self):
        record = {
            "id": "ADR-X-0001",
            "decision": {
                "text": "Text.\n\n```mermaid\nsequenceDiagram\n  A->>B: hi\n```\n"
            },
        }
        got = ji.select_flowcharts(ji.Selected("adr", record))
        self.assertFalse(got.ok)
        self.assertEqual(got.error.data["line"], 4)


class Statements(unittest.TestCase):
    def test_adr_decision_units(self):
        got = ji.select_statements(ji.Selected("adr", RECORDS[ADR]))
        texts = [s.text for s in got.value]
        self.assertEqual(len(texts), 9)
        self.assertTrue(texts[0].startswith("task.close dispatches by bead role"))
        self.assertTrue(texts[0].endswith("each edge and decision has one REQ."))
        self.assertFalse(any("Key Principles" in t or "flowchart" in t for t in texts))
        self.assertTrue(
            texts[3].startswith("- A completed close runs four checks in order")
        )

    def test_repeated_text_stays_separate(self):
        record = {
            "id": "ADR-X-0001",
            "decision": {"text": "### Sub\n\nSame. Two sentences.\n\n- Same.\n- Same."},
        }
        got = ji.select_statements(ji.Selected("adr", record)).value
        self.assertEqual(
            [(s.ordinal, s.text) for s in got],
            [(1, "Same. Two sentences."), (2, "- Same."), (3, "- Same.")],
        )
        self.assertEqual(len({s.location for s in got}), 3)

    def test_requirement_modals(self):
        record = {
            "id": "NFR-X-0001",
            "requirement_statement": {
                "statements": [
                    {"modal": "Should", "text": "It SHOULD be fast."},
                    {"modal": "MustNot", "text": "It MUST NOT block."},
                    {"modal": "Must", "text": "It MUST finish in 5 s."},
                ]
            },
        }
        got = ji.select_statements(ji.Selected("nfr", record)).value
        self.assertEqual(
            [(s.ordinal, s.modal) for s in got], [(2, "MustNot"), (3, "Must")]
        )


def choice(value, confidence):
    return {
        "type": "choice",
        "choice": value,
        "confidence": confidence,
        "probabilities": {
            value: confidence,
            ("no" if value == "yes" else "yes"): round(1 - confidence, 4),
        },
    }


class AnswerContract(unittest.TestCase):
    """Replayed typed answers for REQ, NFR and ADR records; malformed answers are typed failures, never yes."""

    def setUp(self):
        require_sitr(self)

    def _run(self, kind_record, answer_for):
        chosen = [kind_record]
        given = {
            kind_record.id: ji.CodePointer(
                kind_record.id, "python", QUERY, sources("code/hook.py")
            )
        }
        return ji.check(
            chosen,
            given,
            QUESTIONS,
            lambda rid, body: jj.Ok(answer_for(rid, body)),
            pointer_hint="t",
        )

    def test_req_nfr_adr_typed_answers(self):
        nfr = {
            "id": "NFR-X-0001",
            "requirement_statement": {
                "statements": [{"modal": "Must", "text": "It MUST be quick."}]
            },
        }
        for record in (
            ji.Selected("req", RECORDS[REQS[0]]),
            ji.Selected("nfr", nfr),
            ji.Selected("adr", RECORDS[ADR]),
        ):
            got = self._run(
                record,
                lambda rid, body: {next(iter(body["questions"])): choice("yes", 0.9)},
            )
            self.assertTrue(got.ok, got)
            self.assertTrue(got.value["pass"])

    def test_malformed_answers(self):
        record = ji.Selected("req", RECORDS[REQS[0]])
        for bad in (
            {"meets": choice("maybe", 0.9)},
            {
                "meets": {
                    "type": "choice",
                    "choice": "yes",
                    "confidence": float("nan"),
                    "probabilities": {},
                }
            },
            {
                "meets": {
                    "type": "choice",
                    "choice": "yes",
                    "confidence": 1.5,
                    "probabilities": {},
                }
            },
            {"meets": {"type": "noul", "noul": 0.9}},
            {"meets": "yes"},
            {"meets": choice("yes", 0.9), "why": "free text"},
            {},
        ):
            got = self._run(record, lambda rid, body, bad=bad: bad)
            self.assertFalse(got.ok, bad)
            self.assertEqual(got.error.code, "DECIDR.RESPONSE_INVALID")


class Gate(unittest.TestCase):
    """The quality gate rule per item: below, at and above threshold, and a confident no."""

    ITEM = ji.Item(
        "REQ-X-0001.s1", "REQ-X-0001", "statement", "loc", "meets", "t", {"code": []}
    )

    def _gate(self, runs, threshold=0.6):
        return ji.gate_items([self.ITEM], [{self.ITEM.id: r} for r in runs], threshold)[
            self.ITEM.id
        ]

    def test_threshold_boundaries(self):
        self.assertFalse(
            self._gate([("yes", 0.5), ("yes", 0.59), ("yes", 0.9)])["pass"]
        )
        self.assertTrue(self._gate([("yes", 0.5), ("yes", 0.6), ("yes", 0.9)])["pass"])
        self.assertTrue(self._gate([("yes", 0.61), ("yes", 0.7), ("yes", 0.9)])["pass"])
        self.assertFalse(self._gate([("no", 0.95)] * 3)["pass"])
        self.assertFalse(
            self._gate([("yes", 0.95), ("no", 0.95), ("no", 0.95)])["pass"]
        )
        self.assertTrue(self._gate([("yes", 0.7)] * 3, threshold=0.7)["pass"])
        self.assertFalse(self._gate([("yes", 0.7)] * 3, threshold=0.71)["pass"])

    def test_missing_item_cannot_pass(self):
        got = ji.gate_items(
            [self.ITEM],
            [{self.ITEM.id: ("yes", 0.9)}, {self.ITEM.id: ("yes", 0.9)}, {}],
            0.6,
        )
        self.assertFalse(got[self.ITEM.id]["pass"])
        self.assertFalse(got[self.ITEM.id]["comparable"])

    def test_stray_item_cannot_pass(self):
        runs = [{self.ITEM.id: ("yes", 0.9)}] * 2 + [
            {self.ITEM.id: ("yes", 0.9), "other": ("yes", 0.9)}
        ]
        self.assertFalse(ji.gate_items([self.ITEM], runs, 0.6)[self.ITEM.id]["pass"])

    def test_matches_jev_gate(self):
        import jev_gate

        runs = [("yes", 0.55), ("yes", 0.62), ("no", 0.8)]
        quality = [
            {
                "R": {
                    "record": {"id": "R"},
                    "verdict": c,
                    "waves": [{"reason": [{"id": "q", "choice": c, "confidence": p}]}],
                }
            }
            for c, p in runs
        ]
        self.assertEqual(
            self._gate(runs)["pass"], jev_gate.gate(quality, 0.6)["records"][0]["pass"]
        )


if __name__ == "__main__":
    unittest.main()
