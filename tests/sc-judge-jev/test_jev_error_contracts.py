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
            Loopback(answering(plan_answers()), project=None),
            mock.patch.object(decidr_client, "open_run", opened),
            mock.patch.object(decidr_client, "call_batch_results", sent),
            mock.patch.object(decidr_client, "close_run", closed),
        ):
            source = write(
                directory, "in.jsonl", jsonl([request_line("a"), request_line("b")])
            )
            code, out = run_cli(
                ["batch", "--input", source, "--project", "controlled-project"]
                + ["--timeout", "42", "--max-workers", "2"]
            )
        self.assertEqual(code, 0, out)
        opened.assert_called_once()
        closed.assert_called_once()
        options = opened.call_args.kwargs
        self.assertEqual(
            {
                k: options[k]
                for k in ("model", "project", "timeout_secs", "workers", "cache")
            },
            {
                "model": "loopback",
                "project": "controlled-project",
                "timeout_secs": 42.0,
                "workers": 2,
                "cache": None,
            },
        )
        sent.assert_called_once()
        run, requests = sent.call_args.args
        self.assertEqual(len(requests), 2)
        closed.assert_called_once_with(run)
        self.assertEqual(set(sent.call_args.kwargs), {"abort_on", "on_result"})
        for name in (
            "general_log",
            "agent_role",
            "keyring_service",
            "keyring_account",
            "session_log",
        ):
            self.assertNotIn(name, options)


if __name__ == "__main__":
    unittest.main()
