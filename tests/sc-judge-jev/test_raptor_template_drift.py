"""Local drift check: judge-jev's copied Raptor record templates against Raptor's generated ones.

req-author renders records from ``assets/templates/raptor-<kind>-record.md.j2``, a copy of Raptor's
schema-generated ``templates/<kind>-new.md.j2``. A hand-kept copy drifts from the schema; this test
fails when it has.

Local only: it reads a Raptor git checkout, so it is skipped in CI (``CI`` set) and when no checkout is
found. Point ``RAPTOR_REPO`` at a checkout (default ``~/github/raptor``); ``RAPTOR_REF`` names the ref
to compare with (default ``origin/integration/judge-jev``). It reads the ref with ``git show`` and never
fetches, so run ``git -C $RAPTOR_REPO fetch`` first to compare with the latest.
"""

from __future__ import annotations

import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OURS = ROOT / "plugins/sc-judge-jev/install/templates/skills/judge-jev/assets/templates"
RAPTOR = Path(os.environ.get("RAPTOR_REPO", Path.home() / "github" / "raptor"))
REF = os.environ.get("RAPTOR_REF", "origin/integration/judge-jev")
KINDS = ("req", "nfr", "adr")
PROVENANCE = "# Copied from randlee/raptor "


def _upstream(kind: str) -> str | None:
    """Raptor's template at REF, or None when the checkout or ref is missing."""
    got = subprocess.run(
        ["git", "-C", str(RAPTOR), "show", f"{REF}:templates/{kind}-new.md.j2"],
        capture_output=True,
        text=True,
        check=False,
    )
    return got.stdout if got.returncode == 0 else None


def _ours(kind: str) -> str:
    """Our copy without its provenance line, the one line the copy adds."""
    lines = (
        (OURS / f"raptor-{kind}-record.md.j2")
        .read_text(encoding="utf-8")
        .splitlines(keepends=True)
    )
    return "".join(line for line in lines if not line.startswith(PROVENANCE))


@unittest.skipIf(os.environ.get("CI"), "local only: needs a Raptor checkout")
@unittest.skipUnless(
    (RAPTOR / ".git").exists(), f"no Raptor checkout at {RAPTOR} (set RAPTOR_REPO)"
)
class RaptorTemplateDrift(unittest.TestCase):
    def test_copies_match_raptor(self) -> None:
        for kind in KINDS:
            with self.subTest(kind=kind):
                upstream = _upstream(kind)
                self.assertIsNotNone(
                    upstream, f"{REF}:templates/{kind}-new.md.j2 not found in {RAPTOR}"
                )
                self.assertEqual(
                    _ours(kind),
                    upstream,
                    f"raptor-{kind}-record.md.j2 drifted from Raptor {REF}; recopy it and update "
                    f"its provenance line",
                )


if __name__ == "__main__":
    unittest.main()
