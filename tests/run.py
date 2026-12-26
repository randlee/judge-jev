#!/usr/bin/env python3
"""Run unittest with outbound-network protection in this interpreter and children.

python tests/run.py discover -v -s tests/sc-judge-jev
"""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent / "offline"))
from network_guard import install

install()
if __name__ == "__main__":
    arguments = (
        sys.argv
        if len(sys.argv) > 1
        else [
            sys.argv[0],
            "discover",
            "-s",
            str(Path(__file__).resolve().parent / "sc-judge-jev"),
        ]
    )
    unittest.main(module=None, argv=arguments)
