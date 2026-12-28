"""The implements check (REQ-JEV-0228..0231): replayed close-hook fixtures, the Mermaid subset, statement selection, the
yes/no answer contract, the per-item gate and preflight. No live model: every answer comes from a fixed map keyed by
item identity and run, and a sentinel fails any live call. sitr runs for real on fixed source files."""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import sqlite3
import sys
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from jev_support import SKILL, Loopback
import jev_implements as ji
import jev_judge as jj
import jev_store
from test_jev_judge import run_cli, write

FIXTURES = Path(__file__).parent / "fixtures" / "implements"
INDEX = json.loads((FIXTURES / "index.json").read_text(encoding="utf-8"))
RECORDS = {r["id"]: r for r in INDEX["requirements"] + INDEX["decisions"]}
ADR = "ADR-ABD-0003"
REQS = [f"REQ-ABD-00{n:02d}" for n in range(9, 18)]
REPO = INDEX["metadata"]["repository"]
QUERY = "(function_definition name: (identifier) @name) @fn"  # @name is a helper capture; only @fn is judged
FULL = FIXTURES / "checkouts" / "full"
MISSING = FIXTURES / "checkouts" / "missing-inbox"
ROWS = jj.pointer_rows(INDEX["implementation_pointers"], "index.json").value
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


def sources(*paths, root=FULL):
    return tuple(ji.Source(p, (root / p).read_text(encoding="utf-8")) for p in paths)


def code_pointer(rid, paths=("code/hook.py",), query=QUERY, root=FULL, **over):
    fields = dict(
        id=f"ptr-{rid}",
        record_id=rid,
        repo_id=REPO,
        path_glob=paths[0] if len(paths) == 1 else "code",
        language="python",
        query=query,
        capture="fn",
        expect="at_least_one",
        kind="implementation",
        sources=sources(*paths, root=root),
    )
    fields.update(over)
    return ji.CodePointer(**fields)


def pointers(ids, root=FULL, query=None):
    """The fixture index's pointer rows for ``ids``, resolved in ``root`` as the atm-bd checkout."""
    got = jj.resolve_pointers(ROWS, list(ids), {REPO: root})
    assert got.ok, got
    if query is not None:
        return {
            rid: [ji.CodePointer(**{**p.__dict__, "query": query}) for p in ps]
            for rid, ps in got.value.items()
        }
    return got.value


def pointer_id(rid, path):
    for row in ROWS:
        if row.record_id == rid and (row.path_glob == path or row.path_glob == "code"):
            return row.id, row.kind
    raise KeyError((rid, path))


def selected(*ids):
    return [ji.Selected(rid.split("-")[0].lower(), RECORDS[rid]) for rid in ids]


def captures(path, *spans, root=FULL):
    """Expected captures of ``path``: (start line, end line) pairs, text cut from the file by line."""
    lines = (root / path).read_text(encoding="utf-8").split("\n")
    out = []
    for start, end in spans:
        text = "\n".join(lines[start - 1 : end]).strip()
        out.append((path, start, end, text))
    return out


FULL_CODE = captures("code/hook.py", (8, 11), (14, 48), (51, 52), (56, 57)) + captures(
    "code/profile.py", (7, 8)
)
MISSING_CODE = captures(
    "code/hook.py", (8, 11), (14, 42), (45, 46), (50, 51), root=MISSING
) + captures("code/profile.py", (7, 8), root=MISSING)


def payload_code(path_spans, rid):
    """The exact ``state.code`` entries for (path, start line, end line, text) captures: capture name ``fn`` and byte
    offsets computed from the fixture file, independent of the code under test."""
    out = []
    for path, start, end, text in path_spans:
        lines = (FULL / path).read_text(encoding="utf-8").split("\n")
        pointer, kind = pointer_id(rid, path)
        line_start = sum(len(line.encode("utf-8")) + 1 for line in lines[: start - 1])
        first = lines[start - 1]
        start_byte = line_start + len(
            first[: len(first) - len(first.lstrip())].encode("utf-8")
        )
        out.append(
            {
                "repo_id": REPO,
                "pointer": pointer,
                "kind": kind,
                "path": path,
                "name": "fn",
                "start_line": start,
                "end_line": end,
                "start_byte": start_byte,
                "end_byte": start_byte + len(text.encode("utf-8")),
                "text": text,
            }
        )
    return out


# ADR-ABD-0003 Decision: every nonempty paragraph and list item, by 1-based decision.text line (REQ-JEV-0228)
ADR_STATEMENT_LINES = (1, 19, 21, 23, 24, 25, 26, 27, 28, 29)
# the flowchart body is decision.text lines 4..16 (inside the fence at line 3); the ten edges are lines 5..14
FLOWCHART_LINES = range(4, 17)
EDGE_LINES = range(5, 15)


def check_selected(selected, pointers, questions, provider, **options):
    """Prepare the same controlled inputs as the CLI before exercising the batch check."""
    prepared = ji.preflight(
        selected, pointers, extractor=options.pop("extractor", ji.default_extractor)
    )
    return (
        ji.check(prepared.value, questions, provider, **options)
        if prepared.ok
        else prepared
    )


def serial_provider(provider):
    """Adapt controlled single answers to the internal batch-provider boundary."""

    def provide(requests):
        answers = []
        for rid, body in requests:
            got = provider(rid, body)
            if not got.ok:
                return got
            answers.append(got.value)
        return jj.Ok(answers)

    return provide


class Recorder:
    """The answer provider: a fixed map keyed by request id (item and run), with every request recorded."""

    def __init__(self, answers):
        self.provide = jj.implements_provider(None, answers, {})
        self.requests = {}

    def __call__(self, requests):
        self.requests.update(requests)
        return self.provide(requests)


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
            got = check_selected(selected(*ids), pointers(ids), QUESTIONS, provider)
        self.assertTrue(got.ok, got)
        data = got.value
        items = {item["id"]: item for item in data["items"]}
        statements = [f"{ADR}.s{i}" for i in range(1, 11)] + [
            f"{rid}.s{i}"
            for rid in REQS
            for i in range(
                1, len(RECORDS[rid]["requirement_statement"]["statements"]) + 1
            )
        ]
        edges = [f"{ADR}.m1.e{i}" for i in range(1, 11)]
        self.assertEqual(sorted(items), sorted(statements + edges))
        self.assertEqual(len(statements), 10 + 15)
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
        self._assert_exact_payloads(provider.requests)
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

    def _assert_exact_payloads(self, requests):
        """RQA-F003: every request is compared whole (equality, not subsets) with a payload built from the fixtures."""
        decision = RECORDS[ADR]["decision"]["text"].split("\n")
        flowchart = "\n".join(decision[n - 1] for n in FLOWCHART_LINES)
        self.assertTrue(flowchart.startswith('flowchart TD\n  req["Typed request'))
        self.assertTrue(flowchart.endswith("style plugin stroke-dasharray: 4 3"))
        expected = {}
        for n, line in enumerate(ADR_STATEMENT_LINES, 1):
            expected[f"{ADR}.s{n}"] = (
                "meets",
                {
                    "record": RECORDS[ADR],
                    "statement": {
                        "location": f"decision.text line {line}",
                        "modal": None,
                        "text": decision[line - 1].strip(),
                    },
                    "code": payload_code(FULL_CODE, ADR),
                },
            )
        for rid in REQS:
            for n, st in enumerate(
                RECORDS[rid]["requirement_statement"]["statements"], 1
            ):
                expected[f"{rid}.s{n}"] = (
                    "meets",
                    {
                        "record": RECORDS[rid],
                        "statement": {
                            "location": f"requirement_statement.statements[{n}]",
                            "modal": st["modal"],
                            "text": st["text"],
                        },
                        "code": payload_code(FULL_CODE, rid),
                    },
                )
        for n, ((source, source_text, target, target_text), line) in enumerate(
            zip(EDGES, EDGE_LINES), 1
        ):
            expected[f"{ADR}.m1.e{n}"] = (
                "implements",
                {
                    "record": RECORDS[ADR],
                    "flowchart": flowchart,
                    "edge": {
                        "text": decision[line - 1].strip(),
                        "line": line,
                        "source": {"id": source, "text": source_text},
                        "target": {"id": target, "text": target_text},
                        "label": None,
                    },
                    "code": payload_code(FULL_CODE, ADR),
                },
            )
        self.assertEqual(
            expected[f"{ADR}.m1.e1"][1]["edge"]["text"],
            'req["Typed request, this phase\'s dev/fix bead"] --> match["Match task_op.outcome"]',
        )
        self.assertEqual(len(expected), 10 + 15 + 10)
        self.assertEqual(
            set(requests), {f"{i}/r{r}" for i in expected for r in (1, 2, 3)}
        )
        for request_id, body in requests.items():
            question, state = expected[request_id.rsplit("/r", 1)[0]]
            self.assertEqual(
                body,
                {
                    "model": jj.DEFAULT_MODEL,
                    "state": state,
                    "questions": {question: QUESTIONS[question]},
                },
                request_id,
            )

    def test_missing_inbox_edge(self):
        provider = Recorder(load_answers("missing-inbox.json"))
        with no_live_model():
            got = check_selected(
                selected(ADR),
                pointers([ADR], MISSING),
                QUESTIONS,
                provider,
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

    def test_the_report_carries_borderline_items_records_and_failures(self):
        # REQ-JEV-0226 / REQ-JEV-0230: one edge at a fixed 0.58 median passes flagged borderline; the inbox edge still
        # fails on its confident no, unflagged; the record is flagged and still fails
        answers = load_answers("missing-inbox.json")
        edge = sorted(
            k.split("/")[0] for k in answers if k.split("/")[0] != INBOX_EDGE
        )[0]
        for run in (1, 2, 3):
            answers[f"{edge}/r{run}"] = {
                "implements": {
                    "type": "choice",
                    "choice": "yes",
                    "confidence": 0.58,
                    "probabilities": {"yes": 0.58, "no": 0.42},
                }
            }
        with no_live_model():
            got = check_selected(
                selected(ADR), pointers([ADR], MISSING), QUESTIONS, Recorder(answers)
            )
        assert isinstance(got, jj.Ok), got
        data = got.value
        items = {item["id"]: item for item in data["items"]}
        self.assertEqual(
            (items[edge]["pass"], items[edge]["median"], items[edge]["borderline"]),
            (True, 0.58, True),
        )
        self.assertEqual([i for i, item in items.items() if item["borderline"]], [edge])
        self.assertEqual(
            [(f["id"], f["borderline"]) for f in data["failed"]], [(INBOX_EDGE, False)]
        )
        self.assertEqual(
            (data["records"][0]["borderline"], data["records"][0]["pass"]),
            (True, False),
        )

    def test_missing_answer_fails(self):
        answers = load_answers("missing-inbox.json")
        del answers[f"{INBOX_EDGE}/r2"]
        with no_live_model():
            got = check_selected(
                selected(ADR),
                pointers([ADR], MISSING),
                QUESTIONS,
                Recorder(answers),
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
            got = check_selected(chosen, given, QUESTIONS, serial_provider(provider))
        self.assertFalse(got.ok)
        self.assertEqual(calls, [])
        return got.error

    def test_no_pointer_is_not_judged_and_makes_no_request(self):
        calls = []

        def provider(request_id, body):
            calls.append(request_id)
            return jj.Ok({})

        with no_live_model():
            got = check_selected(
                selected(ADR), {}, QUESTIONS, serial_provider(provider)
            )
        self.assertTrue(got.ok, got)
        self.assertEqual(calls, [])
        self.assertFalse(got.value["pass"])  # no judged record: no passing verdict
        self.assertEqual(got.value["judged"], 0)
        self.assertEqual(got.value["not_judged"], [ADR])
        self.assertEqual(
            got.value["records"],
            [
                {
                    "id": ADR,
                    "kind": "adr",
                    "judged": False,
                    "reason": "no_pointer",
                    "pass": None,
                }
            ],
        )

    def test_unpointed_record_does_not_block_or_pass_others(self):
        provider = Recorder(load_answers("close-hook.json"))
        record = {**RECORDS[REQS[0]], "id": "REQ-ABD-0099"}
        with no_live_model():
            got = check_selected(
                [*selected(REQS[0]), ji.Selected("req", record)],
                pointers([REQS[0]]),
                QUESTIONS,
                provider,
            )
        self.assertTrue(got.ok, got)
        self.assertEqual(
            (got.value["judged"], got.value["not_judged"]), (1, ["REQ-ABD-0099"])
        )
        self.assertTrue(got.value["pass"])
        self.assertTrue(all(r.startswith(REQS[0]) for r in provider.requests))

    def test_excess_captures_for_exactly_one_makes_no_request(self):
        given = {
            ADR: [code_pointer(ADR, expect="exactly_one")]
        }  # hook.py holds four functions
        error = self._refused(selected(ADR), given)
        self.assertEqual(error.code, "INPUT.MALFORMED")
        self.assertEqual((error.data["field"], error.data["found"]), ("expect", 4))
        self.assertEqual(error.data["pointer"], f"ptr-{ADR}")

    def test_helper_captures_are_ignored_and_rows_from_two_repositories_join(self):
        provider = Recorder(load_answers("close-hook.json"))
        other = code_pointer(
            REQS[3],
            ("code/profile.py",),
            id="ptr-other",
            repo_id="urn:raptor:repo:other",
            expect="exactly_one",
            kind="test",
        )
        with no_live_model():
            got = check_selected(
                selected(REQS[3]),
                {REQS[3]: [code_pointer(REQS[3]), other]},
                QUESTIONS,
                provider,
            )
        self.assertTrue(got.ok, got)
        code = provider.requests["REQ-ABD-0012.s1/r1"]["state"]["code"]
        self.assertEqual({c["name"] for c in code}, {"fn"})
        self.assertEqual(
            [(c["repo_id"], c["pointer"], c["kind"], c["path"]) for c in code],
            [(REPO, f"ptr-{REQS[3]}", "implementation", "code/hook.py")] * 4
            + [("urn:raptor:repo:other", "ptr-other", "test", "code/profile.py")],
        )
        self.assertEqual(len(got.value["records"][0]["pointers"]), 2)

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
        self.assertEqual(error.data["paths"], ["code/hook.py"])
        self.assertEqual(error.data["pointer"], pointer_id(ADR, "code/hook.py")[0])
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
            got = check_selected(
                selected(REQS[3]),
                pointers([REQS[3]]),
                QUESTIONS,
                provider,
            )
        self.assertTrue(got.ok, got)
        paths = {c[0] for c in code_of(provider.requests["REQ-ABD-0012.s2/r1"])}
        self.assertEqual(paths, {"code/hook.py", "code/profile.py"})


FRESH = {
    "repo_id": REPO,
    "state": "fresh",
    "differing_paths": [],
    "recorded_commit": "c0ffee",
    "current_commit": "c0ffee",
    "remedy": None,
}
STALE = {
    "repo_id": REPO,
    "state": "stale",
    "differing_paths": [".raptor/implements/close-hook.toml", "docs/requirements.md"],
    "recorded_commit": "c0ffee",
    "current_commit": "decade",
    "remedy": "Snapshot is stale; re-run the deliberate repository import to regenerate it. Nothing was changed.",
}


class RaptorStub:
    """A controlled stand-in for ``raptor implements freshness``: fixed stdout and exit code, argv recorded."""

    def __init__(self, d, exit_code=0, payload=FRESH, stdout=None):
        self.log = Path(d) / "raptor-argv.jsonl"
        script = Path(d) / "raptor_stub.py"
        text = stdout if stdout is not None else json.dumps(payload)
        script.write_text(
            "import json, sys\n"
            f"open({str(self.log)!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
            f"sys.stdout.write({text!r} + '\\n')\n"
            f"sys.exit({exit_code})\n",
            encoding="utf-8",
        )
        # The stub always runs under this interpreter (sys.executable): a .cmd wrapper on Windows, a sh wrapper
        # elsewhere, so no shebang or file association decides how it runs.
        if os.name == "nt":
            self.path = Path(d) / "raptor-stub.cmd"
            self.path.write_text(
                f'@"{sys.executable}" "{script}" %*\r\n', encoding="utf-8"
            )
        else:
            self.path = Path(d) / "raptor-stub"
            self.path.write_text(
                f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n',
                encoding="utf-8",
            )
            self.path.chmod(0o755)

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]


@contextlib.contextmanager
def raptor(exit_code=0, payload=FRESH, stdout=None):
    with tempfile.TemporaryDirectory() as d:
        stub = RaptorStub(d, exit_code, payload, stdout)
        with mock.patch.dict(os.environ, {jj.RAPTOR_ENV: str(stub.path)}):
            yield stub


@contextlib.contextmanager
def records_repository():
    """A records repository whose docs/ and .raptor/ judge-jev must never read (the source-parser sentinel): only the
    Raptor freshness process (the stub) owns those reads."""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        for name in (
            "docs/requirements.md",
            ".raptor/implements/close-hook.toml",
            ".raptor/sources.toml",
        ):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text("sentinel\n", encoding="utf-8")
        forbidden = (root / "docs", root / ".raptor")
        real_open = io.open

        def guarded(file, *args, **kwargs):
            if isinstance(file, (str, os.PathLike)):
                target = Path(file).resolve()
                if any(target == f or f in target.parents for f in forbidden):
                    raise AssertionError(
                        f"judge-jev read a record/pointer source: {target}"
                    )
            return real_open(file, *args, **kwargs)

        with mock.patch("builtins.open", guarded), mock.patch("io.open", guarded):
            yield root


def pointer_db(d, rows, records=None):
    """A Raptor SQLite snapshot holding ``rows`` in implementation_pointers (the REQ-RAP-0014 column order)."""
    columns = list(jj.PointerRow.model_fields)
    path = Path(d) / "raptor.sqlite"
    connection = sqlite3.connect(path)
    with connection:
        for table in ("requirements", "decisions"):
            records_of = (records or INDEX)[table]
            keys = sorted({k for r in records_of for k in r})
            connection.execute(
                f"CREATE TABLE {table} ({', '.join(k + ' TEXT' for k in keys)})"
            )
            connection.executemany(
                f"INSERT INTO {table} VALUES ({', '.join('?' for _ in keys)})",
                [
                    [
                        json.dumps(r[k])
                        if isinstance(r.get(k), (dict, list))
                        else r.get(k)
                        for k in keys
                    ]
                    for r in records_of
                ],
            )
        connection.execute(
            f"CREATE TABLE implementation_pointers ({', '.join(c + ' TEXT' for c in columns)})"
        )
        connection.executemany(
            f"INSERT INTO implementation_pointers VALUES ({', '.join('?' for _ in columns)})",
            [[row[c] for c in columns] for row in rows],
        )
    connection.close()
    return str(path)


def index_with(d, rows=None, drop_pointers=False):
    index = json.loads(json.dumps(INDEX))
    if drop_pointers:
        del index["implementation_pointers"]
    elif rows is not None:
        index["implementation_pointers"] = rows
    return write(d, "index.json", index)


def row_for(rid, **over):
    base = next(r for r in INDEX["implementation_pointers"] if r["record_id"] == rid)
    return {**base, **over}


class Cli(unittest.TestCase):
    def setUp(self):
        require_sitr(self)

    def _run(self, *argv, index=None, checkout=FULL, records_root=None, extra=()):
        args = ["implements", *argv]
        if index is not False:
            args += ["--index", index or str(FIXTURES / "index.json")]
        if checkout is not None:
            args += ["--checkout", f"{REPO}={checkout}"]
        if records_root is not None:
            args += ["--records-root", str(records_root)]
        with no_live_model():
            return run_cli([*args, *extra])

    def test_replay_through_the_cli(self):
        with raptor() as stub, records_repository() as records:
            code, out = self._run(
                "--adr",
                ADR,
                checkout=MISSING,
                records_root=records,
                extra=(
                    "--answers-file",
                    str(FIXTURES / "answers" / "missing-inbox.json"),
                ),
            )
            calls = stub.calls()
        self.assertEqual(code, 0, out)
        self.assertTrue(out["success"])
        self.assertFalse(out["data"]["pass"])
        self.assertEqual([f["id"] for f in out["data"]["failed"]], [INBOX_EDGE])
        # the freshness command reads the records repository (its HEAD), never the code checkout
        self.assertEqual(
            calls,
            [
                [
                    "implements",
                    "freshness",
                    "--records-root",
                    str(records),
                    "--index",
                    str(FIXTURES / "index.json"),
                ]
            ],
        )

    def test_a_live_run_asks_jev_every_time_and_stores_each_item(self):
        def reply(body):
            return {qid: choice("yes", 0.9) for qid in body["questions"]}

        args = ["implements", "--req", REQS[0], "--index", str(FIXTURES / "index.json")]
        args += ["--checkout", f"{REPO}={FULL}"]
        with raptor(), Loopback(reply) as live:
            for asked in (
                6,
                12,
            ):  # the second run asks again: nothing is from the cache
                code, out = run_cli(args)
                self.assertEqual((code, out["data"]["pass"]), (0, True), out)
                self.assertEqual(len(live.bodies), asked)
            read = jev_store.complete_run(out["data"]["run_id"], "implements").value
        ids = [f"{REQS[0]}.s1", f"{REQS[0]}.s2"]
        self.assertEqual([item["id"] for item in out["data"]["items"]], ids)
        self.assertEqual([row["item_id"] for row in read["results"]], ids)
        for row in read["results"]:
            self.assertEqual(
                (row["verdict"], row["min_confidence"], row["attempts"]),
                ("yes", 0.9, 3),
            )
            self.assertEqual([s["role"] for s in row["sessions"]], ["r1", "r2", "r3"])
            for session in row["sessions"]:
                self.assertIn(
                    session["request"]["state"], [b["state"] for b in live.bodies[6:]]
                )

    def test_dry_run_calls_nothing(self):
        with raptor():
            code, out = self._run("--adr", ADR, extra=("--dry-run",))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["data"]["items"], 20)
        self.assertEqual(out["data"]["runs"], 3)
        (record,) = out["data"]["records"]
        self.assertEqual(
            [(p["path_glob"], p["expect"], p["sources"]) for p in record["pointers"]],
            [
                ("code/hook.py", "at_least_one", ["code/hook.py"]),
                ("code/profile.py", "exactly_one", ["code/profile.py"]),
            ],
        )

    def test_db_and_index_give_the_same_requests(self):
        with raptor() as stub, tempfile.TemporaryDirectory() as d:
            db = pointer_db(d, INDEX["implementation_pointers"])
            _, from_index = self._run(
                "--adr", ADR, "--req", REQS[3], extra=("--dry-run",)
            )
            code, from_db = self._run(
                "--adr",
                ADR,
                "--req",
                REQS[3],
                index=False,
                extra=("--dry-run", "--db", db),
            )
            both, out = self._run("--adr", ADR, extra=("--dry-run", "--db", db))
            calls = stub.calls()
        self.assertEqual(code, 0, from_db)
        self.assertEqual(from_db["data"]["requests"], from_index["data"]["requests"])
        self.assertEqual(calls[1][-2:], ["--db", db])
        self.assertEqual(calls[0][-2:], ["--index", str(FIXTURES / "index.json")])
        self.assertEqual((both, out["error"]["code"]), (2, "VALIDATION.INPUT"))

    def test_db_error_paths(self):
        with raptor(), tempfile.TemporaryDirectory() as d:
            code, out = self._run(
                "--adr",
                ADR,
                index=False,
                extra=("--dry-run", "--db", str(Path(d) / "none.sqlite")),
            )
            self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MISSING"))
            empty = Path(d) / "empty.sqlite"
            sqlite3.connect(empty).close()
            code, out = self._run(
                "--adr", ADR, index=False, extra=("--dry-run", "--db", str(empty))
            )
            self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MALFORMED"))
            garbage = Path(d) / "garbage.sqlite"
            garbage.write_bytes(b"not a database at all" * 10)
            self.assertEqual(
                jj.db_pointer_rows(str(garbage)).error.code, "INPUT.MALFORMED"
            )
            self.assertEqual(
                jj.db_pointer_rows(str(empty)).error.code, "INPUT.MALFORMED"
            )
            self.assertEqual(
                jj.db_pointer_rows(str(Path(d) / "none")).error.code, "INPUT.MISSING"
            )
            bad = pointer_db(d, [row_for(ADR, expect="many")])
            self.assertEqual(jj.db_pointer_rows(bad).error.code, "INPUT.MALFORMED")

    def test_two_checkouts_and_two_rows_for_one_record(self):
        other_repo = "urn:raptor:repo:other"
        with tempfile.TemporaryDirectory() as d, raptor():
            other = Path(d) / "other"
            (other / "lib").mkdir(parents=True)
            (other / "lib" / "close.py").write_text(
                "def close_other():\n    return 1\n", encoding="utf-8"
            )
            rows = INDEX["implementation_pointers"] + [
                row_for(
                    REQS[3],
                    id="ptr-other0000000001",
                    repo_id=other_repo,
                    path_glob="lib/**/*.py",
                    kind="test",
                )
            ]
            index = index_with(d, rows)
            code, out = self._run(
                "--req",
                REQS[3],
                index=index,
                extra=("--checkout", f"{other_repo}={other}", "--dry-run"),
            )
            self.assertEqual(code, 0, out)
            state = out["data"]["requests"][0]["request"]["state"]
            self.assertEqual(
                [(c["repo_id"], c["path"]) for c in state["code"]],
                [("urn:raptor:repo:atm-bd", "code/hook.py")] * 4
                + [
                    ("urn:raptor:repo:atm-bd", "code/profile.py"),
                    (other_repo, "lib/close.py"),
                ],
            )
            # the second repository's mapping is required: without it, INPUT.MISSING names its repo_id
            code, out = self._run("--req", REQS[3], index=index, extra=("--dry-run",))
        self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MISSING"))
        self.assertIn(other_repo, out["error"]["message"])
        self.assertIn(f"--checkout {other_repo}=", out["error"]["suggested_action"])

    def test_missing_checkout_and_missing_source(self):
        with raptor():
            code, out = self._run("--adr", ADR, checkout=None, extra=("--dry-run",))
            self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MISSING"))
            self.assertEqual(out["data"]["repo_id"], REPO)
            code, out = self._run(
                "--adr",
                ADR,
                checkout=FIXTURES / "no-such-checkout",
                extra=("--dry-run",),
            )
            self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MISSING"))
            with tempfile.TemporaryDirectory() as d:
                index = index_with(d, [row_for(ADR, path_glob="code/gone.py")])
                code, out = self._run("--adr", ADR, index=index, extra=("--dry-run",))
        self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MISSING"))
        self.assertEqual(
            (out["data"]["field"], out["data"]["record"]), ("path_glob", ADR)
        )

    def test_unsafe_path_glob_and_invalid_utf8(self):
        with raptor(), tempfile.TemporaryDirectory() as d:
            for bad in ("../x.py", "/etc/passwd"):
                index = index_with(d, [row_for(ADR, path_glob=bad)])
                code, out = self._run("--adr", ADR, index=index, extra=("--dry-run",))
                self.assertEqual(
                    (code, out["error"]["code"]), (2, "INPUT.MALFORMED"), bad
                )
            checkout = Path(d) / "checkout"
            checkout.mkdir()
            (checkout / "bad.py").write_bytes(b"def f():\n    return '\xff'\n")
            index = index_with(d, [row_for(ADR, path_glob="bad.py")])
            code, out = self._run(
                "--adr", ADR, index=index, checkout=checkout, extra=("--dry-run",)
            )
        self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MALFORMED"))
        self.assertIn("UTF-8", out["error"]["message"])

    def test_malformed_pointer_rows(self):
        cases = {
            "bad expect": [row_for(ADR, expect="many")],
            "bad kind": [row_for(ADR, kind="docs")],
            "blank capture": [row_for(ADR, capture=" ")],
            "missing query": [{k: v for k, v in row_for(ADR).items() if k != "query"}],
            "not a string": [row_for(ADR, language=3)],
            "repeated id": [row_for(ADR), row_for(ADR)],
            "not a list": {"rows": []},
        }
        with raptor(), tempfile.TemporaryDirectory() as d:
            for name, rows in cases.items():
                code, out = self._run(
                    "--adr", ADR, index=index_with(d, rows), extra=("--dry-run",)
                )
                self.assertEqual(
                    (code, out["error"]["code"]), (2, "INPUT.MALFORMED"), name
                )
                self.assertTrue(out["error"]["suggested_action"], name)
            code, out = self._run(
                "--adr",
                ADR,
                index=index_with(d, drop_pointers=True),
                extra=("--dry-run",),
            )
        self.assertEqual((code, out["error"]["code"]), (2, "INPUT.MALFORMED"))

    def test_record_without_pointer_is_not_judged(self):
        with raptor(), tempfile.TemporaryDirectory() as d:
            index = index_with(
                d,
                [r for r in INDEX["implementation_pointers"] if r["record_id"] != ADR],
            )
            code, out = self._run(
                "--adr",
                ADR,
                index=index,
                extra=("--answers-file", str(FIXTURES / "answers" / "close-hook.json")),
            )
        self.assertEqual(code, 0, out)
        self.assertFalse(out["data"]["pass"])
        self.assertEqual((out["data"]["judged"], out["data"]["not_judged"]), (0, [ADR]))
        self.assertEqual(out["data"]["items"], [])

    def test_runs_must_be_three(self):
        code, out = self._run("--adr", ADR, extra=("--runs", "2", "--dry-run"))
        self.assertEqual((code, out["error"]["code"]), (2, "VALIDATION.INPUT"))

    def test_pointers_flag_is_gone(self):
        with raptor():
            code, _out = self._run(
                "--adr", ADR, extra=("--pointers", "p.json", "--dry-run")
            )
        self.assertEqual(code, 2)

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


def pointer_row(**over):
    return jj.PointerRow.model_validate({**row_for(ADR), **over})


class DbValues(unittest.TestCase):
    """PQA-F003: only Raptor's object/array columns are JSON-decoded; any other text stays exactly as stored."""

    def test_only_known_json_columns_are_decoded(self):
        self.assertEqual(
            jj._db_value("requirements", "title", "[1]", "db").value, "[1]"
        )
        self.assertEqual(
            jj._db_value("decisions", "owner", '{"a": 1}', "db").value, '{"a": 1}'
        )
        self.assertEqual(
            jj._db_value(
                "requirements", "requirement_statement", '{"statements": []}', "db"
            ).value,
            {"statements": []},
        )
        self.assertEqual(
            jj._db_value("decisions", "related_documents", "[]", "db").value, []
        )
        self.assertIsNone(jj._db_value("decisions", "superseded_by", None, "db").value)
        for bad in ("not json", "1", '"text"'):
            self.assertEqual(
                jj._db_value("decisions", "decision", bad, "db").error.code,
                "INPUT.MALFORMED",
                bad,
            )

    def test_db_records_keep_plain_text_that_looks_like_json(self):
        records = json.loads(
            json.dumps({t: INDEX[t] for t in ("requirements", "decisions")})
        )
        records["requirements"][0]["title"] = "[1]"
        records["decisions"][0]["title"] = '{"not": "decoded"}'
        with tempfile.TemporaryDirectory() as d:
            tables = jj._db_tables(
                pointer_db(d, INDEX["implementation_pointers"], records)
            )
        self.assertTrue(tables.ok, tables)
        requirement = tables.value[records["requirements"][0]["id"]][1]
        decision = tables.value[ADR][1]
        self.assertEqual(requirement["title"], "[1]")
        self.assertEqual(decision["title"], '{"not": "decoded"}')
        self.assertEqual(
            requirement["requirement_statement"],
            records["requirements"][0]["requirement_statement"],
        )
        self.assertEqual(decision["decision"], RECORDS[ADR]["decision"])

    def test_malformed_json_column_is_refused(self):
        records = json.loads(
            json.dumps({t: INDEX[t] for t in ("requirements", "decisions")})
        )
        records["decisions"][0]["decision"] = (
            "plain"  # stored as text, not Raptor's JSON object
        )
        with tempfile.TemporaryDirectory() as d:
            got = jj._db_tables(
                pointer_db(d, INDEX["implementation_pointers"], records)
            )
        self.assertEqual(got.error.code, "INPUT.MALFORMED")
        self.assertIn("decisions.decision", got.error.message)
        self.assertEqual(
            {
                k: got.error.data[k]
                for k in ("table", "column", "record", "found", "expected")
            },
            {
                "table": "decisions",
                "column": "decision",
                "record": ADR,
                "found": "non-JSON text",
                "expected": "JSON object or array",
            },
        )
        self.assertTrue(got.error.data["snapshot"].endswith("raptor.sqlite"))
        self.assertIn("upgrade judge-jev", got.error.action)
        self.assertIn("regenerating will not help", got.error.action)

    def test_scalar_json_in_a_json_column_names_its_type(self):
        got = jj._db_value(
            "requirements", "success_criteria", "1", "db.sqlite", "REQ-X-0001"
        )
        self.assertEqual(
            (got.error.code, got.error.data["found"], got.error.data["record"]),
            ("INPUT.MALFORMED", "int", "REQ-X-0001"),
        )


class PathGlob(unittest.TestCase):
    """Raptor's path_glob expansion and checkout listing, on fixed folders (no sitr, no model)."""

    FILES = [
        "README.md",
        "Src/d.py",
        "src/a.py",
        "src/deep/b.py",
        "src/deep/c.rs",
        "src/e.pyi",
    ]

    def test_file_directory_and_posix_glob(self):
        py = jj.POINTER_EXTENSIONS["python"]
        self.assertEqual(
            jj.expand_path_glob("README.md", self.FILES, py), ["README.md"]
        )
        self.assertEqual(
            jj.expand_path_glob("src", self.FILES, py),
            ["src/a.py", "src/deep/b.py", "src/e.pyi"],
        )
        self.assertEqual(
            jj.expand_path_glob("src/", self.FILES, py),
            ["src/a.py", "src/deep/b.py", "src/e.pyi"],
        )
        self.assertEqual(
            jj.expand_path_glob(".", self.FILES, py),
            ["Src/d.py", "src/a.py", "src/deep/b.py", "src/e.pyi"],
        )
        self.assertEqual(jj.expand_path_glob("src/*.py", self.FILES, py), ["src/a.py"])
        self.assertEqual(
            jj.expand_path_glob("src/**/*.py", self.FILES, py),
            ["src/a.py", "src/deep/b.py"],
        )
        self.assertEqual(jj.expand_path_glob("s?c/*.py", self.FILES, py), ["src/a.py"])
        self.assertEqual(
            jj.expand_path_glob("[Ss]rc/[!a]*.py", self.FILES, py), ["Src/d.py"]
        )
        self.assertEqual(
            jj.expand_path_glob("**/*.rs", self.FILES, jj.POINTER_EXTENSIONS["rust"]),
            ["src/deep/c.rs"],
        )
        self.assertEqual(jj.expand_path_glob("missing/*.py", self.FILES, py), [])

    def _checkout(self, d):
        root = Path(d) / "checkout"
        for name, text in (
            ("src/a.py", "def a():\n    pass\n"),
            ("src/deep/b.py", "def b():\n    pass\n"),
            ("src/notes.txt", "x\n"),
            ("lib.go", "package x\n"),
        ):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8")
        return root

    def test_directory_and_glob_rows_resolve(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._checkout(d)
            for glob, expected in (
                ("src", ["src/a.py", "src/deep/b.py"]),
                ("src/**/*.py", ["src/a.py", "src/deep/b.py"]),
                ("src/*.py", ["src/a.py"]),
            ):
                got = jj.resolve_pointer(pointer_row(path_glob=glob), {REPO: root}, {})
                self.assertTrue(got.ok, got)
                self.assertEqual([s.path for s in got.value.sources], expected, glob)
            got = jj.resolve_pointer(
                pointer_row(path_glob="nothing/*.py"), {REPO: root}, {}
            )
            self.assertEqual(
                got.value.sources, ()
            )  # empty glob: extraction reports IMPLEMENTS.NO_MATCH

    def test_other_language_is_refused_for_folder_or_glob_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._checkout(d)
            for glob in (".", "*.go"):
                got = jj.resolve_pointer(
                    pointer_row(path_glob=glob, language="go"), {REPO: root}, {}
                )
                self.assertEqual(
                    (got.error.code, got.error.data["field"]),
                    ("INPUT.MALFORMED", "language"),
                    glob,
                )
            got = jj.resolve_pointer(
                pointer_row(path_glob="lib.go", language="go"), {REPO: root}, {}
            )
            self.assertTrue(got.ok, got)
            self.assertEqual([s.path for s in got.value.sources], ["lib.go"])

    @unittest.skipIf(
        os.name == "nt", "creating a symbolic link needs extra privileges on Windows"
    )
    def test_source_resolving_outside_the_checkout_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._checkout(d)
            outside = Path(d) / "outside.py"
            outside.write_text("def x():\n    pass\n", encoding="utf-8")
            (root / "src" / "link.py").symlink_to(outside)
            got = jj.resolve_pointer(
                pointer_row(path_glob="src/link.py"), {REPO: root}, {}
            )
        self.assertEqual(
            (got.error.code, got.error.data["field"]), ("INPUT.MALFORMED", "path_glob")
        )
        self.assertIn("outside the checkout", got.error.message)

    def test_checkout_files_on_a_plain_folder(self):
        with tempfile.TemporaryDirectory() as d:
            root = self._checkout(d)
            with mock.patch("subprocess.run", side_effect=OSError("no git")):
                listed = jj.checkout_files(root)
        self.assertEqual(
            listed, ["lib.go", "src/a.py", "src/deep/b.py", "src/notes.txt"]
        )

    def test_checkout_files_on_a_git_folder_skips_ignored_files(self):
        import shutil
        import subprocess

        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        with tempfile.TemporaryDirectory() as d:
            root = self._checkout(d)
            (root / ".gitignore").write_text("build/\n", encoding="utf-8")
            (root / "build").mkdir()
            (root / "build" / "gen.py").write_text(
                "def g():\n    pass\n", encoding="utf-8"
            )
            subprocess.run(
                ["git", "init", "-q", str(root)], check=True, stdin=subprocess.DEVNULL
            )
            listed = jj.checkout_files(root)
            got = jj.resolve_pointer(pointer_row(path_glob="."), {REPO: root}, {})
        self.assertEqual(
            listed,
            [".gitignore", "lib.go", "src/a.py", "src/deep/b.py", "src/notes.txt"],
        )
        self.assertEqual(
            [s.path for s in got.value.sources], ["src/a.py", "src/deep/b.py"]
        )


class Freshness(unittest.TestCase):
    """REQ-JEV-0230: Raptor's read-only freshness command, replayed through a controlled stub, runs before any request."""

    def _cli(self, *extra):
        with no_live_model(), records_repository() as records:
            return run_cli(
                [
                    "implements",
                    "--adr",
                    ADR,
                    "--index",
                    str(FIXTURES / "index.json"),
                    "--checkout",
                    f"{REPO}={FULL}",
                    "--records-root",
                    str(records),
                    "--answers-file",
                    str(FIXTURES / "answers" / "close-hook.json"),
                    *extra,
                ]
            )

    def test_stale_is_index_stale_naming_paths_and_remedy(self):
        provider = mock.Mock(side_effect=AssertionError("answer provider reached"))
        with (
            raptor(1, STALE),
            mock.patch.object(jj, "implements_provider", provider),
        ):
            code, out = self._cli()
        provider.assert_not_called()
        self.assertEqual((code, out["error"]["code"]), (2, "INDEX.STALE"))
        for path in STALE["differing_paths"]:
            self.assertIn(path, out["error"]["message"])
        self.assertIn("decade", out["error"]["message"])
        self.assertIn("regenerate", out["error"]["suggested_action"].lower())
        self.assertEqual(out["data"]["differing_paths"], STALE["differing_paths"])

    def test_stale_blocks_a_dry_run_too(self):
        with raptor(1, STALE):
            code, out = self._cli("--dry-run")
        self.assertEqual((code, out["error"]["code"]), (2, "INDEX.STALE"))

    def test_fresh_proceeds(self):
        with raptor(0, FRESH):
            code, out = self._cli("--dry-run")
        self.assertEqual(code, 0, out)

    def test_error_diagnostics_are_typed_input_refusals(self):
        for raptor_code, expected in (
            ("SNAPSHOT_UNREADABLE", "INPUT.MISSING"),
            ("SNAPSHOT_INVALID", "INPUT.MALFORMED"),
            ("COMMIT_UNREADABLE", "INPUT.MISSING"),
        ):
            payload = {
                "error": {
                    "code": raptor_code,
                    "message": "x: broken",
                    "action": "Fix or supply the named input; nothing was changed.",
                }
            }
            with raptor(2, payload):
                code, out = self._cli("--dry-run")
            self.assertEqual((code, out["error"]["code"]), (2, expected), raptor_code)
            self.assertEqual(out["data"]["raptor_code"], raptor_code)

    def test_unexpected_output_is_a_dependency_error_never_fresh(self):
        for exit_code, stdout in (
            (0, "not json"),
            (0, json.dumps({**FRESH, "state": "stale"})),
            (3, json.dumps(FRESH)),
        ):
            with raptor(exit_code, stdout=stdout):
                code, out = self._cli("--dry-run")
            self.assertEqual(
                (code, out["error"]["code"]), (2, "DEPENDENCY.RAPTOR"), stdout
            )

    def test_raptor_flag_takes_precedence_over_the_environment(self):
        with tempfile.TemporaryDirectory() as d:
            flag = RaptorStub(d, 0, FRESH)
            with raptor(1, STALE) as env_stub:
                code, out = self._cli("--dry-run", "--raptor", str(flag.path))
                env_calls = env_stub.calls()
            self.assertEqual(code, 0, out)
            self.assertEqual(len(flag.calls()), 1)
        self.assertEqual(env_calls, [])

    def test_absent_raptor_is_a_dependency_error(self):
        with mock.patch.dict(
            os.environ, {jj.RAPTOR_ENV: str(FIXTURES / "no-such-raptor")}
        ):
            code, out = self._cli("--dry-run")
        self.assertEqual((code, out["error"]["code"]), (2, "DEPENDENCY.RAPTOR"))
        self.assertIn(jj.RAPTOR_ENV, out["error"]["suggested_action"])
        with mock.patch.dict(os.environ, {jj.RAPTOR_ENV: "", "PATH": ""}):
            code, out = self._cli("--dry-run")
        self.assertEqual((code, out["error"]["code"]), (2, "DEPENDENCY.RAPTOR"))


class CliRefusals(unittest.TestCase):
    """PQA-F001: every cmd_implements refusal branch is exit 2 with its typed code, before any request (dry run or not)."""

    def setUp(self):
        stub = raptor()
        stub.__enter__()
        self.addCleanup(stub.__exit__, None, None, None)

    def _cli(self, *argv, index=None, live=False):
        args = [
            "implements",
            *argv,
            "--index",
            index or str(FIXTURES / "index.json"),
            "--checkout",
            f"{REPO}={FULL}",
        ]
        if not live:
            args.append("--dry-run")
        with no_live_model():
            return run_cli(args)

    def _refused(self, expected, *argv, **kw):
        code, out = self._cli(*argv, **kw)
        self.assertEqual((code, out["error"]["code"]), (2, expected), out)
        self.assertFalse(out["success"])
        return out["error"]

    def test_unknown_record(self):
        error = self._refused("RECORD.NOT_FOUND", "--req", "REQ-ABD-9999")
        self.assertIn("REQ-ABD-9999", error["message"])

    def test_kind_mismatch(self):
        self._refused("VALIDATION.INPUT", "--req", ADR)
        self._refused("VALIDATION.INPUT", "--adr", REQS[0])
        self._refused("VALIDATION.INPUT", "--nfr", REQS[0])

    def test_empty_record_id(self):
        self._refused("VALIDATION.INPUT", "--req", "")

    def test_bad_checkout_argument(self):
        for bad in ("no-equals", "=path", "repo="):
            self._refused("VALIDATION.INPUT", "--req", REQS[0], "--checkout", bad)
        self._refused("VALIDATION.INPUT", "--req", REQS[0], "--checkout", f"{REPO}=x")

    def test_record_with_import_diagnostics(self):
        index = json.loads(json.dumps(INDEX))
        index["diagnostics"]["issues"] = [
            {"id": REQS[0], "message": "unresolved reference"}
        ]
        with tempfile.TemporaryDirectory() as d:
            error = self._refused(
                "RECORD.DIAGNOSTICS",
                "--req",
                REQS[0],
                index=write(d, "index.json", index),
            )
        self.assertIn(REQS[0], error["message"])

    def test_bad_threshold(self):
        for bad in ("1.5", "-0.1"):
            self._refused("VALIDATION.INPUT", "--req", REQS[0], "--threshold", bad)

    def test_live_run_refuses_in_preflight_before_any_request(self):
        """Not a dry run: the preflight refusal still precedes consent, logging and any request."""
        with tempfile.TemporaryDirectory() as d:
            index = index_with(
                d, [row_for(ADR), row_for(REQS[0], path_glob="code/gone.py")]
            )
            error = self._refused(
                "INPUT.MISSING",
                "--adr",
                ADR,
                "--req",
                REQS[0],
                index=index,
                live=True,
            )
        self.assertIn(REQS[0], error["message"])


def fake_extractor(result):
    """A deterministic stand-in for sitr's query(): returns ``result`` for every source."""
    return lambda language, text, query: result


def capture(**over):
    base = {
        "name": "fn",
        "start_line": 1,
        "end_line": 2,
        "start_byte": 0,
        "end_byte": 5,
        "text": "def f",
    }
    return {**base, **over}


class PreflightErrors(unittest.TestCase):
    """PQA-F002: preflight and extraction refusals, driven by fixed inputs and a fake extractor (no sitr, no model)."""

    REQ = {
        "id": "REQ-X-0001",
        "requirement_statement": {
            "statements": [{"modal": "Must", "text": "It MUST work."}]
        },
    }

    def _pointer(self, rid="REQ-X-0001", **over):
        fields = dict(
            id=f"t#{rid}",
            record_id=rid,
            repo_id=REPO,
            path_glob="a.py",
            language="python",
            query=QUERY,
            capture="fn",
            expect="at_least_one",
            kind="implementation",
            sources=(ji.Source("a.py", "def f(): pass\n"),),
        )
        fields.update(over)
        return [ji.CodePointer(**fields)]

    def _preflight(self, chosen, given, extractor=None):
        return ji.preflight(
            chosen,
            given,
            extractor=extractor or fake_extractor({"ok": True, "value": [capture()]}),
        )

    def _code(self, got):
        self.assertFalse(got.ok, got)
        self.assertTrue(got.error.action)
        return got.error.code

    def test_nothing_selected(self):
        self.assertEqual(self._code(self._preflight([], {})), "VALIDATION.INPUT")

    def test_unknown_kind(self):
        got = self._preflight(
            [ji.Selected("spec", self.REQ)], {"REQ-X-0001": self._pointer()}
        )
        self.assertEqual(self._code(got), "VALIDATION.INPUT")

    def test_selected_twice(self):
        chosen = [ji.Selected("req", self.REQ)] * 2
        got = self._preflight(chosen, {"REQ-X-0001": self._pointer()})
        self.assertEqual(self._code(got), "VALIDATION.INPUT")
        self.assertIn("twice", got.error.message)

    def test_malformed_pointer(self):
        for pointer in (
            self._pointer(record_id="REQ-X-0002"),
            self._pointer(language=" "),
            self._pointer(query=""),
            self._pointer(capture=""),
            self._pointer(expect="many"),
            self._pointer(kind="docs"),
        ):
            got = self._preflight(
                [ji.Selected("req", self.REQ)], {"REQ-X-0001": pointer}
            )
            self.assertEqual(self._code(got), "INPUT.MALFORMED", pointer)

    def test_adr_without_decision_text(self):
        for record in (
            {"id": "ADR-X-0001"},
            {"id": "ADR-X-0001", "decision": {"text": "  "}},
        ):
            got = self._preflight(
                [ji.Selected("adr", record)],
                {"ADR-X-0001": self._pointer("ADR-X-0001")},
            )
            self.assertEqual(self._code(got), "RECORD.TEXT")

    def test_bad_requirement_statements(self):
        for section in (
            {},
            {"statements": "x"},
            {"statements": [{"modal": "Must", "text": " "}]},
        ):
            record = {"id": "REQ-X-0001", "requirement_statement": section}
            got = self._preflight(
                [ji.Selected("req", record)], {"REQ-X-0001": self._pointer()}
            )
            self.assertEqual(self._code(got), "RECORD.STATEMENTS", section)

    def test_no_item_to_check(self):
        record = {
            "id": "REQ-X-0001",
            "requirement_statement": {"statements": [{"modal": "Should", "text": "x"}]},
        }
        got = self._preflight(
            [ji.Selected("req", record)], {"REQ-X-0001": self._pointer()}
        )
        self.assertEqual(self._code(got), "RECORD.STATEMENTS")

    def test_dependency_error_passes_through(self):
        failed = {
            "ok": False,
            "error": {
                "id": "DEPENDENCY.SC_DECIDR",
                "message": "no grammar",
                "action": "x",
            },
        }
        got = self._preflight(
            [ji.Selected("req", self.REQ)],
            {"REQ-X-0001": self._pointer()},
            fake_extractor(failed),
        )
        self.assertEqual(self._code(got), "DEPENDENCY.SC_DECIDR")

    def test_query_error_is_malformed_input(self):
        failed = {"ok": False, "error": {"id": "QUERY.INVALID", "message": "bad query"}}
        got = self._preflight(
            [ji.Selected("req", self.REQ)],
            {"REQ-X-0001": self._pointer()},
            fake_extractor(failed),
        )
        self.assertEqual(self._code(got), "INPUT.MALFORMED")
        self.assertIn("bad query", got.error.message)
        self.assertEqual(got.error.data["path"], "a.py")

    def test_no_capture_is_no_match(self):
        for value in ([], None, [capture(text="   ")]):
            got = self._preflight(
                [ji.Selected("req", self.REQ)],
                {"REQ-X-0001": self._pointer()},
                fake_extractor({"ok": True, "value": value}),
            )
            self.assertEqual(self._code(got), "IMPLEMENTS.NO_MATCH", value)

    def test_malformed_sitr_output_is_typed_not_raised(self):
        """PBP-001-F001: a non-integer span (e.g. start_byte "a") is a typed refusal, never a traceback."""
        for value in (
            "captures",
            ["not an object"],
            [capture(start_byte="a")],
            [capture(end_byte=None)],
            [capture(start_line=1.5)],
            [capture(end_line=True)],
            [capture(start_byte=-1)],
            [capture(text=7)],
        ):
            got = self._preflight(
                [ji.Selected("req", self.REQ)],
                {"REQ-X-0001": self._pointer()},
                fake_extractor({"ok": True, "value": value}),
            )
            self.assertEqual(self._code(got), "DEPENDENCY.SC_DECIDR", value)
            self.assertIn("malformed capture", got.error.message)

    def test_well_formed_capture_is_kept_whole(self):
        got = self._preflight(
            [ji.Selected("req", self.REQ)], {"REQ-X-0001": self._pointer()}
        )
        self.assertTrue(got.ok, got)
        self.assertEqual(
            got.value.items[0].state["code"],
            [
                {
                    "repo_id": REPO,
                    "pointer": "t#REQ-X-0001",
                    "kind": "implementation",
                    "path": "a.py",
                    "name": "fn",
                    "start_line": 1,
                    "end_line": 2,
                    "start_byte": 0,
                    "end_byte": 5,
                    "text": "def f",
                }
            ],
        )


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
        # REQ-JEV-0228 as written: every nonempty paragraph (the bold label too) and list item; no Mermaid
        self.assertEqual(len(texts), 10)
        self.assertTrue(texts[0].startswith("task.close dispatches by bead role"))
        self.assertTrue(texts[0].endswith("each edge and decision has one REQ."))
        self.assertEqual(texts[2], "**Key Principles:**")
        self.assertFalse(any("flowchart" in t for t in texts))
        self.assertTrue(
            texts[4].startswith("- A completed close runs four checks in order")
        )

    def test_bold_label_and_code_fence_are_units_mermaid_and_headings_are_not(self):
        record = {
            "id": "ADR-X-0001",
            "decision": {
                "text": "### Sub\n\n**Label:**\n\nProse.\n\n```text\nliteral\n```\n\n"
                '```mermaid\nflowchart TD\n  a["A"] --> b["B"]\n```\n\n- Item.'
            },
        }
        got = ji.select_statements(ji.Selected("adr", record)).value
        self.assertEqual(
            [s.text for s in got],
            ["**Label:**", "Prose.", "```text\nliteral\n```", "- Item."],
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
        def provide(rid, body):
            got = jj.implements_provider(None, {rid: answer_for(rid, body)}, {})(
                [(rid, body)]
            )
            return jj.Ok(got.value[0]) if got.ok else got

        return check_selected(
            [kind_record],
            {kind_record.id: [code_pointer(kind_record.id)]},
            QUESTIONS,
            serial_provider(provide),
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

    def test_live_typed_choice_answer(self):
        """The live client returns ChoiceAnswer values; accept those through typed_choice and the full check."""
        live_answer = jj.decidr_client.ChoiceAnswer("yes", 0.9, {"yes": 0.9, "no": 0.1})
        direct = ji.typed_choice({"meets": live_answer}, "meets", "r")
        self.assertTrue(direct.ok, direct)
        self.assertEqual(direct.value, ("yes", 0.9))

        got = check_selected(
            selected(REQS[0]),
            {REQS[0]: [code_pointer(REQS[0])]},
            QUESTIONS,
            serial_provider(
                lambda rid, body: jj.Ok({next(iter(body["questions"])): live_answer})
            ),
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

    def test_extra_answer_keys_are_invalid_never_yes(self):
        """RQA-F002: a confident yes carrying a free-text explanation (or any other key) is refused, not passed."""
        record = ji.Selected("req", RECORDS[REQS[0]])
        for extra in ("explanation", "reason", "rationale", "notes"):
            answer = dict(choice("yes", 0.9), **{extra: "looks fine"})
            got = self._run(record, lambda rid, body, a=answer: {"meets": a})
            self.assertFalse(got.ok, extra)
            self.assertEqual(got.error.code, "DECIDR.RESPONSE_INVALID", extra)
            self.assertIn(extra, got.error.message)
        direct = ji.typed_choice(
            {"meets": dict(choice("yes", 0.9), explanation="x")}, "meets", "r"
        )
        self.assertFalse(direct.ok)
        self.assertEqual(direct.error.code, "DECIDR.RESPONSE_INVALID")
        self.assertEqual(
            self._run(record, lambda rid, body: {"meets": choice("yes", 0.9)}).value[
                "pass"
            ],
            True,
        )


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
            self._gate([("yes", 0.5), ("yes", 0.549), ("yes", 0.9)])["pass"]
        )
        # the quality gate's borderline band (REQ-JEV-0226, REQ-JEV-0230): 0.59 passes, flagged for review
        borderline = self._gate([("yes", 0.5), ("yes", 0.59), ("yes", 0.9)])
        self.assertEqual((borderline["pass"], borderline["borderline"]), (True, True))
        self.assertTrue(self._gate([("yes", 0.5), ("yes", 0.6), ("yes", 0.9)])["pass"])
        self.assertTrue(self._gate([("yes", 0.61), ("yes", 0.7), ("yes", 0.9)])["pass"])
        self.assertFalse(self._gate([("no", 0.95)] * 3)["pass"])
        self.assertFalse(
            self._gate([("yes", 0.95), ("no", 0.95), ("no", 0.95)])["pass"]
        )
        # adjacent to the band's lower edge at t = 0.7 (0.65 inclusive)
        self.assertTrue(self._gate([("yes", 0.65)] * 3, threshold=0.7)["pass"])
        self.assertFalse(self._gate([("yes", 0.649)] * 3, threshold=0.7)["pass"])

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
