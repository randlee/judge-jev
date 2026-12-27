"""The client rendered from the installed wheel, on the real wheel."""

import json
from importlib import metadata
from pathlib import Path
import unittest

from jev_support import Loopback
import decidr_client
import jev_judge


class ConsumerAdoptionTests(unittest.TestCase):
    def test_shared_default_codes_preserve_wheel_message_and_recovery(self):
        for error_id, category, expected in (
            ("test", "quota", "DECIDR.RATE_LIMITED"),
            ("test", "busy", "DECIDR.OVERLOADED"),
            ("test", "network", "DECIDR.NETWORK"),
            ("test", "validation", "DECIDR.VALIDATION"),
            ("test", "response_invalid", "DECIDR.RESPONSE_INVALID"),
            ("decision.context_exceeded", "validation", "DECIDR.CONTEXT_EXCEEDED"),
        ):
            with self.subTest(id=error_id, category=category):
                error = decidr_client.wheel_error(
                    {
                        "id": error_id,
                        "category": category,
                        "message": "Rust message",
                        "action": "Rust recovery",
                    }
                )
                self.assertEqual(
                    (error.code, error.message, error.action),
                    (expected, "Rust message", "Rust recovery"),
                )

    def test_judge_imports_rendered_client(self):
        self.assertIs(jev_judge.decidr_client, decidr_client)
        self.assertEqual(decidr_client.SC_DECIDR_VERSION, metadata.version("sc-decidr"))

    def test_sitr_extraction_reaches_a_request(self):
        source = Path(__file__).parent / "fixtures" / "sitr_match.rs"
        captures = decidr_client.extract(
            "rust", source.read_text(encoding="utf-8"), "(match_expression) @match"
        )["value"]
        self.assertTrue(captures)
        prompt = "\n".join(capture["text"] for capture in captures)
        self.assertIn("match", prompt)
        request = {
            "model": "loopback",
            "state": prompt,
            "questions": {"q": {"type": "noul", "instructions": "Is it a match?"}},
        }
        with Loopback(lambda body: {"q": {"type": "noul", "noul": 0.5}}) as server:
            run = decidr_client.open_run("test", model="loopback", workers=1)["value"]
            try:
                result = decidr_client.call_result(
                    run, json.dumps(request), abort_on=frozenset(), category_codes={}
                )
            finally:
                decidr_client.close_run(run)
                del run
        self.assertTrue(result["ok"], result)
        self.assertEqual([body["state"] for body in server.bodies], [prompt])


if __name__ == "__main__":
    unittest.main()
