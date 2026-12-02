#!/usr/bin/env python3
"""Install the pinned sc-compose CLI release on GitHub-hosted CI runners."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import zipfile


VERSION = "1.9.0"
DOWNLOAD_TIMEOUT_SECONDS = 300
VERSION_TIMEOUT_SECONDS = 30
ASSETS = {
    ("linux", "x86_64"): (
        f"sc-compose_{VERSION}_x86_64-unknown-linux-gnu.tar.gz",
        "0f98747d9c1cba60a60f6e37d3eca2ccd2aa2f733348883b57705fe6a8d1b108",
    ),
    ("linux", "aarch64"): (
        f"sc-compose_{VERSION}_aarch64-unknown-linux-gnu.tar.gz",
        "a19525c38cbd12eb6e6521d087b7944901aca5e9707bbb71b671ea264df44330",
    ),
    ("darwin", "x86_64"): (
        f"sc-compose_{VERSION}_x86_64-apple-darwin.tar.gz",
        "df494af114a94d5d5d38b4f1a2018dd2f08b14b1d1b21dd9a2bff6d320d1e8f8",
    ),
    ("darwin", "aarch64"): (
        f"sc-compose_{VERSION}_aarch64-apple-darwin.tar.gz",
        "10b2d5f43ce6f2df847c31ba9763f4e66fdeae8262e0375784d79460564ddfef",
    ),
    ("win32", "x86_64"): (
        f"sc-compose_{VERSION}_x86_64-pc-windows-msvc.zip",
        "20349bd3a0618f14601586261fe1b09c05d82642dfb3104bfcca5e51534a8bdd",
    ),
}


def normalized_machine() -> str:
    machine = platform.machine().lower()
    return {"amd64": "x86_64", "arm64": "aarch64"}.get(machine, machine)


def executable_name() -> str:
    return "sc-compose.exe" if sys.platform == "win32" else "sc-compose"


def safe_member(name: str) -> None:
    path = Path(name)
    if path.is_absolute() or ".." in path.parts:
        raise RuntimeError("release archive contains an unsafe path")


def extract(archive: Path, destination: Path) -> None:
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.infolist():
                safe_member(member.filename)
            bundle.extractall(destination)
    else:
        with tarfile.open(archive, "r:gz") as bundle:
            for member in bundle.getmembers():
                safe_member(member.name)
                if member.issym() or member.islnk():
                    raise RuntimeError("release archive must not contain links")
            bundle.extractall(destination)


def main() -> int:
    key = (sys.platform, normalized_machine())
    if key not in ASSETS:
        raise RuntimeError(f"unsupported CI platform: {key[0]} {key[1]}")
    asset, expected = ASSETS[key]
    runner_temp = Path(os.environ.get("RUNNER_TEMP") or tempfile.gettempdir())
    install_dir = runner_temp / f"sc-compose-{VERSION}-bin"
    install_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runner_temp) as temporary:
        archive = Path(temporary) / asset
        subprocess.run(
            [
                "gh",
                "release",
                "download",
                f"v{VERSION}",
                "--repo",
                "randlee/sc-compose",
                "--pattern",
                asset,
                "--dir",
                temporary,
            ],
            check=True,
            stdin=subprocess.DEVNULL,
            timeout=DOWNLOAD_TIMEOUT_SECONDS,
        )
        actual = hashlib.sha256(archive.read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError("sc-compose release checksum mismatch")
        extracted = Path(temporary) / "extracted"
        extracted.mkdir()
        extract(archive, extracted)
        binary_name = executable_name()
        matches = [path for path in extracted.rglob(binary_name) if path.is_file()]
        if len(matches) != 1:
            raise RuntimeError("sc-compose release archive lacks one executable")
        target = install_dir / binary_name
        shutil.copy2(matches[0], target)
        target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    version = subprocess.run(
        [str(target), "--version"],
        capture_output=True,
        text=True,
        check=True,
        stdin=subprocess.DEVNULL,
        timeout=VERSION_TIMEOUT_SECONDS,
    ).stdout.strip()
    if version != f"sc-compose {VERSION}":
        raise RuntimeError(f"unexpected sc-compose version: {version}")
    github_path = os.environ.get("GITHUB_PATH")
    if github_path:
        with open(github_path, "a", encoding="utf-8") as handle:
            handle.write(str(install_dir) + "\n")
    print(version)
    print(f"installed to {install_dir}")
    return 0


def run(entry=None) -> int:
    """main() with the judge-jev exit convention: 0 installed, 2 for any failure (never 1, never a traceback)."""
    try:
        return (entry or main)()
    except subprocess.TimeoutExpired as exc:
        print(
            f"install_sc_compose_ci: subprocess timed out after {exc.timeout}s: {exc.cmd!r}",
            file=sys.stderr,
        )
        return 2
    except (
        RuntimeError,
        OSError,
        subprocess.CalledProcessError,
        tarfile.TarError,
        zipfile.BadZipFile,
    ) as exc:
        # exit 2, like every judge-jev CLI: the install could not be done (there is no exit 1)
        print(f"install_sc_compose_ci: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - anything else is still "could not install", not a traceback
        print(
            f"install_sc_compose_ci: unexpected {type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(run())
