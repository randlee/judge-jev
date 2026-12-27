"""Direct wheel imports are limited to the rendered client and shared judging helpers."""

import ast
import unittest

from jev_support import SCRIPTS


def wheel_imports(path):
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = (
            [alias.name for alias in node.names]
            if isinstance(node, ast.Import)
            else ([node.module or ""] if isinstance(node, ast.ImportFrom) else [])
        )
        found.update(name for name in names if name.split(".")[0] == "sc_agent")
    return found


class DecisionCallTests(unittest.TestCase):
    def test_only_the_client_and_shared_judging_helpers_import_the_wheel(self):
        imports = {
            path.name: wheel_imports(path)
            for path in sorted(SCRIPTS.glob("*.py"))
            if wheel_imports(path)
        }
        self.assertEqual(
            set(imports), {"decidr_client.py", "jev_judge.py", "jev_store.py"}
        )
        self.assertEqual(imports["jev_judge.py"], {"sc_agent.judging"})
        self.assertEqual(imports["jev_store.py"], {"sc_agent", "sc_agent.judging"})


if __name__ == "__main__":
    unittest.main()
