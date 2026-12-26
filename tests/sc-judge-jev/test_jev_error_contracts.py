"""Consumer boundary test: what one command passes to the wheel, and what it leaves out."""

import tempfile
import unittest
from unittest import mock

from jev_support import Loopback, answering
import decidr_client  # noqa: E402
from test_jev_judge import (  # noqa: E402
    jsonl,
    plan_answers,
    request_line,
    run_cli,
    write,
)


class ConsumerErrorContracts(unittest.TestCase):
    def test_batch_opens_one_run_with_its_settings_and_default_credentials(self):
        opened = mock.Mock(wraps=decidr_client.open_run)
        sent = mock.Mock(wraps=decidr_client.call_batch_results)
        closed = mock.Mock(wraps=decidr_client.close_run)
        with (
            tempfile.TemporaryDirectory() as directory,
            Loopback(answering(plan_answers()), project=None) as live,
            mock.patch.object(decidr_client, "open_run", opened),
            mock.patch.object(decidr_client, "call_batch_results", sent),
            mock.patch.object(decidr_client, "close_run", closed),
        ):
            live.release_mock_calls(opened, sent, closed)
            source = write(
                directory, "in.jsonl", jsonl([request_line("a"), request_line("b")])
            )
            code, out = run_cli(
                ["batch", "--input", source, "--project", "controlled-project"]
                + ["--timeout", "42", "--max-workers", "2"]
            )
            opened_count, closed_count = opened.call_count, closed.call_count
            sent_count = sent.call_count
            settings_seen = {
                key: opened.call_args.kwargs[key]
                for key in ("model", "project", "timeout_secs", "workers", "cache")
            }
            option_names = set(opened.call_args.kwargs)
            request_count = len(sent.call_args.args[1])
            same_run = closed.call_args.args[0] is sent.call_args.args[0]
            send_options = set(sent.call_args.kwargs)
        self.assertEqual(code, 0, out)
        self.assertEqual((opened_count, closed_count, sent_count), (1, 1, 1))
        self.assertEqual(
            settings_seen,
            {
                "model": "loopback",
                "project": "controlled-project",
                "timeout_secs": 42.0,
                "workers": 2,
                "cache": None,
            },
        )
        self.assertEqual(request_count, 2)
        self.assertTrue(same_run)
        self.assertEqual(send_options, {"abort_on", "on_result"})
        for name in (
            "general_log",
            "agent_role",
            "keyring_service",
            "keyring_account",
            "session_log",
        ):
            self.assertNotIn(name, option_names)


if __name__ == "__main__":
    unittest.main()
