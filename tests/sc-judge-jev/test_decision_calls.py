"""Every use of the sc-decidr wheel goes through the client rendered from its template."""

import ast
import unittest

from jev_support import SCRIPTS


def imports_wheel(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = (
            [alias.name for alias in node.names]
            if isinstance(node, ast.Import)
            else [node.module or ""]
            if isinstance(node, ast.ImportFrom)
            else []
        )
        if any(name.split(".")[0] == "sc_agent" for name in names):
            return True
    return False


class DecisionCallTests(unittest.TestCase):
    def test_only_the_rendered_client_imports_the_wheel(self):
        self.assertEqual(
            [path.name for path in sorted(SCRIPTS.glob("*.py")) if imports_wheel(path)],
            ["decidr_client.py"],
        )


if __name__ == "__main__":
    unittest.main()
