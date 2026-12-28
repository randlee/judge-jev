"""Count work at command boundaries; no clocks, sleeps or scheduler assumptions."""

from collections import Counter
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import jev_support  # noqa: F401 - render scripts
import jev_judge as jj
from test_jev_judge import env, plan_answers, request_line, run_cli, write
from test_quality import INDEX, QualityCase, tree_answers
from jev_support import Loopback
import test_crosscheck as crosscheck
import test_definitions as definitions
import test_implements as implements
from test_implements import (
    ADR,
    FIXTURES,
    MISSING,
    REPO,
    no_live_model,
    raptor,
    records_repository,
    require_sitr,
)


def index_reads(reader):
    return [
        call for call in reader.call_args_list if call.args[1] == "Raptor import index"
    ]


class QualityWork(QualityCase):
    def test_one_index_read_for_all_records_and_no_cache_between_commands(self):
        with mock.patch.object(jj, "read_source", wraps=jj.read_source) as reader:
            code, out = self.quality(
                "--adr", "ADR-T-0001", "--adr", "ADR-T-0001", "--dry-run"
            )
            self.assertEqual(code, 0, out)
            self.assertEqual(len(index_reads(reader)), 1)
            changed = copy.deepcopy(INDEX)
            changed["decisions"][0]["title"] = "The second command reads this title"
            write(self.d, "index.json", changed)
            code, out = self.quality("--adr", "ADR-T-0001", "--dry-run")
            self.assertEqual(code, 0, out)
            self.assertIn("The second command reads this title", str(out))
            self.assertEqual(len(index_reads(reader)), 2)

    def test_each_wave_request_is_composed_once_including_fixture_coverage(self):
        with mock.patch.object(jj, "batch_jobs", wraps=jj.batch_jobs) as compose:
            code, out = self.quality(
                "--adr", "ADR-T-0001", answers={"*": tree_answers("quality-adr.json")}
            )
        self.assertEqual(code, 0, out)
        keys = Counter(
            (call.args[0]["item"]["id"], call.args[0]["questions"][0]["candidate_id"])
            for call in compose.call_args_list
        )
        self.assertEqual(keys, {("ADR-T-0001", "wave-1"): 1})

    def test_low_layer_reuses_the_composed_request_for_coverage_and_dispatch(self):
        source = write(self.d, "requests.jsonl", json.dumps(request_line("one")) + "\n")
        fixture = write(self.d, "batch-answers.json", {"*": plan_answers()})
        with env(), mock.patch.object(jj, "batch_jobs", wraps=jj.batch_jobs) as compose:
            code, out = run_cli(["batch", "--input", source, "--answers-file", fixture])
        self.assertEqual(code, 0, out)
        self.assertEqual(compose.call_count, 1)


class ImplementsWork(unittest.TestCase):
    def test_preflight_and_index_read_happen_once_before_replay(self):
        require_sitr(self)
        with (
            tempfile.TemporaryDirectory() as scratch,
            mock.patch.dict(
                os.environ, {"SC_AGENT_HOME": str(Path(scratch) / "sc-agent")}
            ),
            raptor(),
            records_repository() as records,
            no_live_model(),
            mock.patch.object(
                jj.jev_implements, "preflight", wraps=jj.jev_implements.preflight
            ) as prepare,
            mock.patch.object(jj, "read_source", wraps=jj.read_source) as reader,
        ):
            code, out = run_cli(
                [
                    "implements",
                    "--adr",
                    ADR,
                    "--index",
                    str(FIXTURES / "index.json"),
                    "--checkout",
                    f"{REPO}={MISSING}",
                    "--records-root",
                    str(records),
                    "--answers-file",
                    str(FIXTURES / "answers/missing-inbox.json"),
                ]
            )
        self.assertEqual(code, 0, out)
        self.assertEqual(prepare.call_count, 1)
        self.assertEqual(len(index_reads(reader)), 1)


class ControlledBatches(QualityCase):
    """Hand-deliver replies and inspect the shared client's scheduling boundary."""

    def sender(self, answer_for):
        self.batches, self.completed = [], []

        def send(run, requests, *, on_result=None, abort_on, cache=None):
            self.assertEqual(abort_on, frozenset({"auth"}))
            number = len(self.batches)
            self.batches.append((requests, cache))
            replies = []
            for position, request in enumerate(requests):
                checked = jj.decidr_client.check_answers(
                    request["questions"], answer_for(request)
                )
                self.assertTrue(checked["ok"], checked)
                replies.append(
                    dict(
                        ok=True,
                        position=position,
                        value=checked["value"],
                        run_id=run.run_id["value"],
                        session_id=f"session-{number}-{position}",
                        model_answered="controlled",
                        attempts=1,
                    )
                )
            for position in reversed(range(len(replies))):
                if on_result is not None:
                    on_result(replies[position])
                self.completed.append((number, position))
            return {"ok": True, "value": replies}

        return send

    def failure_window(self, answer_for, failed_position=0):
        """A four-slot client driver; release each reply explicitly, then refill only if uncanceled."""
        state = {"canceled": False, "received": [], "max_in_flight": 0}
        original_open = jj.decidr_client.open_run

        class Run:
            def __init__(self, inner):
                self.inner = inner

            def __getattr__(self, name):
                return getattr(self.inner, name)

            def cancel(self):
                state["canceled"] = True
                return self.inner.cancel()

        def open_run(*args, **kwargs):
            self.assertEqual(kwargs["workers"], 4)
            opened = original_open(*args, **kwargs)
            self.assertTrue(opened["ok"], opened)
            return {**opened, "value": Run(opened["value"])}

        def send(run, requests, *, on_result, abort_on, cache=None):
            self.assertGreaterEqual(len(requests), 6)
            self.assertEqual(abort_on, frozenset({"auth"}))
            pending = list(range(4))
            state["received"].extend(pending)
            state["max_in_flight"] = len(pending)
            next_position, replies = 4, {}
            while pending:
                position = pending.pop(0)
                if position == failed_position:
                    reply = {
                        "ok": False,
                        "error": jj.ClientError(
                            "DECIDR.NETWORK",
                            "controlled network failure",
                            True,
                            data={"category": "network"},
                        ),
                        "position": position,
                        "attempts": 3,
                    }
                else:
                    checked = jj.decidr_client.check_answers(
                        requests[position]["questions"], answer_for(requests[position])
                    )
                    self.assertTrue(checked["ok"], checked)
                    reply = dict(
                        ok=True,
                        value=checked["value"],
                        position=position,
                        run_id=run.run_id["value"],
                        session_id=f"window-{position}",
                        model_answered="controlled",
                        attempts=1,
                    )
                replies[position] = reply
                on_result(reply)
                if not state["canceled"] and next_position < len(requests):
                    pending.append(next_position)
                    state["received"].append(next_position)
                    next_position += 1
                state["max_in_flight"] = max(state["max_in_flight"], len(pending))
            for position in range(next_position, len(requests)):
                reply = {
                    "ok": False,
                    "error": jj.ClientError(
                        "CANCELED", "not started", data={"category": "cancelled"}
                    ),
                    "position": position,
                    "attempts": 0,
                }
                replies[position] = reply
                on_result(reply)
            return {
                "ok": True,
                "value": [replies[position] for position in range(len(requests))],
            }

        return state, open_run, send

    def crosscheck_with_many_packs(self):
        harness = crosscheck.Crosscheck(
            "test_ctrl_c_during_send_exits_130_and_stops_later_packs"
        )
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        index = copy.deepcopy(crosscheck.INDEX)
        index["requirements"].extend(
            crosscheck.requirement(
                f"REQ-T-{number:04d}", f"The CLI MUST preserve value {number}."
            )
            for number in range(100, 107)
        )
        harness.index = write(harness.root, "many.json", index)
        return harness

    def test_crosscheck_network_failure_cancels_queued_packs_after_four_received(self):
        harness = self.crosscheck_with_many_packs()
        state, opening, sender = self.failure_window(
            lambda body: crosscheck.answer_maps(body["questions"])
        )
        with (
            Loopback(lambda _body: self.fail("no native request expected")) as live,
            mock.patch.object(jj.decidr_client, "open_run", opening),
            mock.patch.object(jj.decidr_client, "call_batch_results", sender),
        ):
            code, out = harness.live("--against-all", "--per-request", "1")
            self.assertEqual((code, out["error"]["code"]), (2, "DECIDR.NETWORK"), out)
            self.assertEqual(live.rows("SELECT status FROM result_runs"), [["failed"]])
        self.assertEqual((code, out["error"]["code"]), (2, "DECIDR.NETWORK"))
        self.assertEqual((state["received"], state["max_in_flight"]), ([0, 1, 2, 3], 4))
        self.assertTrue(state["canceled"])

    def test_crosscheck_keeps_the_first_pack_row_when_the_second_pack_fails(self):
        harness = self.crosscheck_with_many_packs()
        state, opening, sender = self.failure_window(
            lambda body: crosscheck.answer_maps(body["questions"]), failed_position=1
        )
        with (
            Loopback(lambda _body: self.fail("no native request expected")) as live,
            mock.patch.object(jj.decidr_client, "open_run", opening),
            mock.patch.object(jj.decidr_client, "call_batch_results", sender),
        ):
            code, out = harness.live("--against-all", "--per-request", "1")
            self.assertEqual((code, out["error"]["code"]), (2, "DECIDR.NETWORK"), out)
            self.assertEqual(live.rows("SELECT seq FROM results ORDER BY seq"), [[0]])
            self.assertEqual(
                live.rows(
                    "SELECT seq, session_id FROM result_sessions ORDER BY seq, ordinal"
                ),
                [[0, "window-0"]],
            )
            self.assertEqual(live.rows("SELECT status FROM result_runs"), [["failed"]])
        self.assertEqual((code, out["error"]["code"]), (2, "DECIDR.NETWORK"))
        self.assertEqual(state["received"], [0, 1, 2, 3, 4])

    def test_implements_network_failure_cancels_queued_items_after_four_received(self):
        require_sitr(self)
        state, opening, sender = self.failure_window(
            lambda body: {
                qid: implements.choice("yes", 0.9) for qid in body["questions"]
            }
        )
        with (
            raptor(),
            records_repository() as records,
            Loopback(lambda _body: self.fail("no native request expected")) as live,
            mock.patch.object(jj.decidr_client, "open_run", opening),
            mock.patch.object(jj.decidr_client, "call_batch_results", sender),
        ):
            code, out = run_cli(
                [
                    "implements",
                    "--adr",
                    ADR,
                    "--index",
                    str(FIXTURES / "index.json"),
                    "--checkout",
                    f"{REPO}={MISSING}",
                    "--records-root",
                    str(records),
                ]
            )
            self.assertEqual(live.rows("SELECT status FROM result_runs"), [["failed"]])
            self.assertEqual(live.rows("SELECT seq FROM results"), [])
        self.assertEqual((code, out["error"]["code"]), (2, "DECIDR.NETWORK"))
        self.assertEqual((state["received"], state["max_in_flight"]), ([0, 1, 2, 3], 4))
        self.assertTrue(state["canceled"])

    def test_crosscheck_batches_packs_and_stores_their_own_sessions_in_input_order(
        self,
    ):
        harness = crosscheck.Crosscheck(
            "test_ctrl_c_during_send_exits_130_and_stops_later_packs"
        )
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        with (
            Loopback(lambda _body: self.fail("no native request expected")) as live,
            mock.patch.object(
                jj.decidr_client,
                "call_batch_results",
                self.sender(lambda body: crosscheck.answer_maps(body["questions"])),
            ),
            mock.patch.object(
                jj.decidr_client, "open_run", wraps=jj.decidr_client.open_run
            ) as opened,
        ):
            code, out = harness.live("--against-all", "--per-request", "1")
            self.assertEqual(code, 0, out)
            rows = live.rows(
                "SELECT seq, session_id FROM result_sessions ORDER BY seq, ordinal"
            )
            self.assertEqual(opened.call_args.kwargs["workers"], 4)
            live.release_mock_calls(opened)
        self.assertEqual(len(self.batches), 1)
        self.assertIsNone(self.batches[0][1])
        self.assertGreater(len(self.batches[0][0]), 1)
        self.assertEqual(rows, [[n, f"session-0-{n}"] for n in range(len(rows))])
        self.assertEqual(
            [p for _batch, p in self.completed], list(reversed(range(len(rows))))
        )

    def test_crosscheck_refusal_stays_a_failure_when_other_inputs_are_canceled(self):
        harness = self.crosscheck_with_many_packs()
        for primary_code, failures in (
            ("AUTH.CREDENTIALS", {1: ("AUTH.CREDENTIALS", "auth")}),
            ("POLICY.DENIED", {1: ("POLICY.DENIED", "policy")}),
            (
                "DECIDR.NETWORK",
                {1: ("DECIDR.NETWORK", "network"), 3: ("AUTH.CREDENTIALS", "auth")},
            ),
        ):

            def send(_run, requests, *, abort_on, **_options):
                self.assertEqual(abort_on, frozenset({"auth"}))
                self.assertGreaterEqual(len(requests), 4)
                return {
                    "ok": True,
                    "value": [
                        {
                            "ok": False,
                            "error": jj.ClientError(
                                failures.get(n, ("CANCELED", "cancelled"))[0],
                                "controlled refusal",
                                data={
                                    "category": failures.get(
                                        n, ("CANCELED", "cancelled")
                                    )[1]
                                },
                            ),
                        }
                        for n in range(len(requests))
                    ],
                }

            with (
                self.subTest(code=primary_code),
                Loopback(lambda _body: self.fail("no native request expected")),
                mock.patch.object(jj.decidr_client, "call_batch_results", send),
            ):
                code, out = harness.live("--against-all", "--per-request", "1")
                self.assertEqual((code, out["error"]["code"]), (2, primary_code))

    def test_implements_batches_all_runs_uncached_and_keeps_each_items_sessions(self):
        require_sitr(self)
        with (
            raptor(),
            records_repository() as records,
            Loopback(lambda _body: self.fail("no native request expected")) as live,
            mock.patch.object(
                jj.decidr_client,
                "call_batch_results",
                self.sender(
                    lambda body: {
                        qid: implements.choice("yes", 0.9) for qid in body["questions"]
                    }
                ),
            ),
            mock.patch.object(
                jj.decidr_client, "open_run", wraps=jj.decidr_client.open_run
            ) as opened,
        ):
            code, out = run_cli(
                [
                    "implements",
                    "--adr",
                    ADR,
                    "--index",
                    str(FIXTURES / "index.json"),
                    "--checkout",
                    f"{REPO}={MISSING}",
                    "--records-root",
                    str(records),
                ]
            )
            self.assertEqual(code, 0, out)
            rows = live.rows(
                "SELECT seq, session_id, role FROM result_sessions ORDER BY seq, ordinal"
            )
            self.assertEqual(opened.call_args.kwargs["workers"], 4)
            self.assertIs(opened.call_args.kwargs["cache"], False)
            live.release_mock_calls(opened)
        count = len(out["data"]["items"])
        self.assertEqual(len(self.batches), 1)
        self.assertIs(self.batches[0][1], False)
        self.assertEqual(len(self.batches[0][0]), count * 3)
        self.assertEqual(
            rows,
            [
                [item, f"session-0-{run * count + item}", f"r{run + 1}"]
                for item in range(count)
                for run in range(3)
            ],
        )

    def test_compare_arms_stay_sequential_and_use_four_workers(self):
        path = write(
            self.d,
            "defs.definitions.ttl",
            definitions.ttl(
                definitions.definition(
                    "x",
                    "fast",
                    "Within five seconds.",
                    "docs/r.md",
                    (definitions.ADR, None),
                )
            ),
        )
        with (
            Loopback(lambda _body: self.fail("no native request expected")) as live,
            mock.patch.object(
                jj.decidr_client,
                "call_batch_results",
                self.sender(lambda _body: tree_answers("quality-adr.json")),
            ),
            mock.patch.object(
                jj.decidr_client, "open_run", wraps=jj.decidr_client.open_run
            ) as opened,
        ):
            code, out = run_cli(
                [
                    "compare-definition",
                    "--adr",
                    "ADR-T-0001",
                    "--index",
                    self.index,
                    "--definitions",
                    path,
                    "--definition",
                    definitions.iri("x"),
                ]
            )
            self.assertEqual(code, 0, out)
            self.assertEqual(opened.call_args.kwargs["workers"], 4)
            live.release_mock_calls(opened)
        self.assertEqual(len(self.batches), 2)
        self.assertEqual(
            [
                bool(requests[0]["state"].get("definitions"))
                for requests, _cache in self.batches
            ],
            [False, True],
        )
        self.assertEqual(self.completed, [(0, 0), (1, 0)])

    def test_quality_auth_error_wins_over_an_earlier_canceled_input(self):
        self.quality_failure({1: ("AUTH.CREDENTIALS", "auth")}, "AUTH.CREDENTIALS")

    def test_quality_network_error_precedes_a_later_auth_failure(self):
        self.quality_failure(
            {1: ("DECIDR.NETWORK", "network"), 3: ("AUTH.CREDENTIALS", "auth")},
            "DECIDR.NETWORK",
        )

    def quality_failure(self, failures, expected):
        changed = copy.deepcopy(INDEX)
        changed["requirements"][0]["requirement_statement"]["statements"] = [
            {"modal": "Must", "text": f"The CLI MUST preserve item {n}."}
            for n in range(6)
        ]
        self.index = write(self.d, "index.json", changed)
        delivered = []

        def send(run, requests, *, on_result, abort_on, **_options):
            self.assertEqual(abort_on, frozenset({"auth"}))
            self.assertEqual(len(requests), 6)
            replies = []
            for position in range(len(requests)):
                code, category = failures.get(position, ("CANCELED", "cancelled"))
                error = jj.ClientError(
                    code, "controlled refusal", data={"category": category}
                )
                replies.append(
                    dict(ok=False, position=position, error=error, attempts=1)
                )
            for position in (1, 3, 2, 0, 4, 5):
                on_result(replies[position])
                delivered.append(position)
            return {"ok": True, "value": replies}

        with (
            Loopback(lambda _body: self.fail("no native request expected")) as live,
            mock.patch.object(jj.decidr_client, "call_batch_results", send),
            mock.patch.object(
                jj.decidr_client, "open_run", wraps=jj.decidr_client.open_run
            ) as opened,
        ):
            code, out = run_cli(
                ["quality", "--req", "REQ-T-0001", "--index", self.index]
            )
            self.assertEqual(opened.call_args.kwargs["workers"], 4)
            live.release_mock_calls(opened)
        self.assertEqual((code, out["error"]["code"]), (2, expected))
        self.assertEqual(out["data"]["statement"]["index"], 2)
        self.assertEqual(delivered, [1, 3, 2, 0, 4, 5])
