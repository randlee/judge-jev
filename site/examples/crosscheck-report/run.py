#!/usr/bin/env python3
"""Rebuild the real crosscheck example with the current installed report script; no Jev calls."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

EXAMPLE = Path(__file__).resolve().parent
ROOT = EXAMPLE.parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=EXAMPLE, help='owner-named output folder (default: this example)')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='crosscheck-report-example-') as folder:
        result = subprocess.run([sys.executable, str(ROOT / 'plugins/sc-judge-jev/install.py'),
                                 '--dest', folder, '--target', 'claude'], capture_output=True, text=True, encoding='utf-8')
        if result.returncode:
            sys.stdout.write(result.stdout)
            sys.stderr.write(result.stderr)
            return result.returncode
        script = Path(folder) / '.claude/skills/judge-jev/scripts/crosscheck_report.py'
        result = subprocess.run([sys.executable, str(script), *map(str, sorted((EXAMPLE / 'inputs').glob('xc-*.json'))),
            '--index', str(EXAMPLE / 'inputs/index.json'), '--out', str(args.output), '--name', 'report',
            '--subject', 'sc-agent-example', '--title', 'Crosscheck example: sc-agent records'],
            capture_output=True, text=True, encoding='utf-8')
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
