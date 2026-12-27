#!/usr/bin/env python3
"""Rebuild the real crosscheck example, from its saved outputs, with the current installed report script; no Jev calls."""

import argparse
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import tempfile

EXAMPLE = Path(__file__).resolve().parent
ROOT = EXAMPLE.parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=EXAMPLE,
        help="owner-named output folder (default: this example)",
    )
    args = parser.parse_args()
    saved = json.loads((EXAMPLE / "report.json").read_text(encoding="utf-8"))
    generated_at = dt.datetime.strptime(
        saved["generated_at"], "%Y-%m-%d %H:%M UTC"
    ).replace(tzinfo=dt.timezone.utc)
    with tempfile.TemporaryDirectory(prefix="crosscheck-report-example-") as folder:
        result = subprocess.run(
            [
                sys.executable,
                str(ROOT / "plugins/sc-judge-jev/install.py"),
                "--dest",
                folder,
                "--target",
                "claude",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if result.returncode:
            sys.stdout.write(result.stdout)
            sys.stderr.write(result.stderr)
            return result.returncode
        scripts = Path(folder) / ".claude/skills/judge-jev/scripts"
        sys.path.insert(0, str(scripts))
        import crosscheck_report as report

        inputs = sorted((EXAMPLE / "inputs").glob("xc-*.json"))
        documents = [
            (p.name, json.loads(p.read_bytes()), p.read_bytes()) for p in inputs
        ]
        report_args = report.parser().parse_args(
            [
                *(name for name, _document, _raw in documents),
                "--index",
                str(EXAMPLE / "inputs/index.json"),
                "--out",
                str(args.output),
                "--name",
                "report",
                "--subject",
                "sc-agent-example",
                "--title",
                "Crosscheck example: sc-agent records",
            ]
        )
        built = report.build(report_args, documents, now=generated_at)
        if not built.ok:
            print(json.dumps(built.error.to_json()))
            return 2
        print(json.dumps({"success": True, "data": built.value, "error": None}))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
