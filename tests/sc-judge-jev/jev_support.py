"""A fresh render of the judge-jev skill's scripts, so every script test runs what an install would run.

``SCRIPTS`` is a strict sc-compose CLI render of every ``scripts/*.py.j2`` and ``references/*.md.j2`` (the same
``sc-compose render --strict`` call plan-anchor's ``layout_support.render_cli`` makes),
laid out beside a copy of the skill's ``assets/`` exactly as installed. With no
``sc-compose`` on PATH importing this module fails: a script test never runs against
unrendered sources. The scripts directory is put on ``sys.path``.
"""

from __future__ import annotations

import atexit
import contextlib
import gc
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from unittest import mock
from pathlib import Path
import shutil
from child_support import run_child
from layout_support import installer, render_command, sc_decidr
import sys
import tempfile
import threading

_home_scratch = tempfile.TemporaryDirectory(prefix="judge-jev-home-")
_home_environment = mock.patch.dict(
    os.environ,
    {
        "HOME": _home_scratch.name,
        "USERPROFILE": _home_scratch.name,
        "SC_AGENT_HOME": str(Path(_home_scratch.name) / "sc-agent"),
    },
)
_home_environment.start()
atexit.register(_home_scratch.cleanup)
atexit.register(_home_environment.stop)


def isolated_test_environment(values=None):
    """Clear test environment while preserving Windows home and socket prerequisites."""
    environment = {
        name: os.environ[name]
        for name in (
            "HOME",
            "USERPROFILE",
            "SC_AGENT_HOME",
            "SYSTEMROOT",
            "TMPDIR",
            "TEMP",
            "TMP",
        )
        if name in os.environ
    }
    supplied = dict(values or {})
    environment.update(supplied)
    if "HOME" in supplied and "USERPROFILE" not in supplied:
        environment["USERPROFILE"] = supplied["HOME"]
    elif "USERPROFILE" in supplied and "HOME" not in supplied:
        environment["HOME"] = supplied["USERPROFILE"]
    return environment


ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "sc-judge-jev"
SKILL_SRC = PLUGIN / "install" / "templates" / "skills" / "judge-jev"
SCRIPT_TEMPLATES = SKILL_SRC / "scripts"
RENDER_VERSION = "0.0.0-test"
_installer = installer()


def _render(dest: Path) -> Path:
    binary = shutil.which("sc-compose")
    if binary is None:
        raise RuntimeError(
            "the script tests need the sc-compose CLI on PATH to render scripts/*.py.j2"
        )
    skill = dest / ".claude" / "skills" / "judge-jev"
    shutil.copytree(SKILL_SRC / "assets", skill / "assets")
    scripts = skill / "scripts"
    scripts.mkdir(parents=True)
    (skill / "references").mkdir()
    templates = [(t, scripts) for t in sorted(SCRIPT_TEMPLATES.glob("*.py.j2"))]
    templates += [
        (t, skill / "references")
        for t in sorted((SKILL_SRC / "references").glob("*.md.j2"))
    ]
    renders = [(t, target / t.name[: -len(".j2")]) for t, target in templates]
    renders.append(
        (_installer.client_template(sc_decidr()), skill / _installer.CLIENT_SCRIPT)
    )
    for template, out in renders:
        proc = run_child(
            render_command(binary, template, out, RENDER_VERSION),
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"sc-compose render {template.name} failed: {proc.stderr[-2000:]}"
            )
        data = out.read_bytes()
        if not data.endswith(b"\n"):
            out.write_bytes(data + b"\n")
    return scripts


_scratch = Path(tempfile.mkdtemp(prefix="judge-jev-render-"))
atexit.register(shutil.rmtree, _scratch, True)
SCRIPTS = _render(_scratch)
SKILL = SCRIPTS.parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with self.server.lock:
            self.server.bodies.append(body)
        reply = self.server.reply(body)
        status, answered = reply if isinstance(reply, tuple) else (200, reply)
        if status == 200:
            answered = {"model": self.server.model, "answers": answered}
        data = json.dumps(answered).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Retry-After", "0")
        self.end_headers()
        self.wfile.write(data)


class Loopback(contextlib.ExitStack):
    """Live calls without Jev: a decision provider on 127.0.0.1, in a new SC_AGENT_HOME, answering the default model.

    ``reply(body)`` gives the answers of one request, or ``(HTTP status, JSON body)``. ``bodies`` are the requests that
    arrived. sc-agent treats the provider as the user's own, so no consent is asked; ``typesafe=True`` makes the
    client take it for TypeSafe, so that the consent of the repository decides."""

    model = "jev-1.13.0"
    active = None

    def __init__(self, reply, *, typesafe=False, project="fixture-project"):
        super().__init__()
        self._reply, self._typesafe, self._project = reply, typesafe, project

    @property
    def bodies(self):
        return self._server.bodies

    def __enter__(self):
        super().__enter__()
        import jev_judge

        root = Path(self.enter_context(tempfile.TemporaryDirectory()))
        # After patches/server teardown, collect unreachable traceback/mock cycles
        # before TemporaryDirectory removes SQLite files (notably on Windows).
        self.callback(gc.collect)
        self.home = root / "sc-agent"
        self.home.mkdir()
        server = self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        server.daemon_threads = True
        server.lock, server.bodies = threading.Lock(), []
        server.reply, server.model = self._reply, self.model
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.callback(thread.join)
        self.callback(server.server_close)
        self.callback(server.shutdown)
        provider = {
            "base_url": f"http://127.0.0.1:{server.server_address[1]}/v1",
            "wire": "systemone",
            "key": "LOOPBACK_KEY",
            "timeout_secs": 30,
        }
        loopback = {
            "short": "loopback",
            "provider": "loopback",
            "id": "jev:1",
            "released": "2026-01-01",
        }
        (self.home / "sc-agent.json").write_text(
            json.dumps({"models": [loopback], "providers": {"loopback": provider}}),
            encoding="utf-8",
        )
        self.env = {
            "HOME": str(root),
            "USERPROFILE": str(root),
            "SC_AGENT_HOME": str(self.home),
            "JUDGE_JEV_TEST_BASE_URL": provider["base_url"],
            "LOOPBACK_KEY": "fixture-key",
            **({"SC_PROJECT": self._project} if self._project else {}),
        }
        self.enter_context(mock.patch.dict(os.environ, self.env))
        self.enter_context(mock.patch.object(Loopback, "active", self))
        self.enter_context(mock.patch.object(jev_judge, "DEFAULT_MODEL", "loopback"))
        client = jev_judge.decidr_client
        self.enter_context(mock.patch.object(client, "_logger_handle", None))
        if self._typesafe:
            self.enter_context(mock.patch.object(client.decidr, "TYPESAFE", "loopback"))
        return self

    def release_mock_calls(self, *recorders):
        """Discard resource-bearing call records after assertions, before cleanup."""
        for recorder in recorders:
            if isinstance(recorder, mock.Mock):
                self.callback(recorder.reset_mock)

    def rows(self, sql, *params):
        """The rows of a query on the session database of this home."""
        import jev_store

        opened = jev_store.open_tables()
        found = opened.value.query(sql, list(params))
        if not found["ok"]:
            raise AssertionError(found)
        return found["value"]


def answering(fixture):
    """A ``Loopback`` reply from one answer per question id, or from a function of the question id."""
    choose = fixture if callable(fixture) else fixture.__getitem__
    return lambda body: {qid: choose(qid) for qid in body["questions"]}


def served(answers):
    """A ``Loopback`` reply from an answers file's entries: the first entry of the request's item, else of any other key,
    that answers exactly the questions asked."""

    def reply(body):
        item = body["state"]["item"]["id"] + "/"
        keys = sorted(answers, key=lambda key: not key.startswith(item))
        for key in keys:
            if (key.startswith(item) or "/" not in key) and set(answers[key]) == set(
                body["questions"]
            ):
                return answers[key]
        raise AssertionError(f"no fixture answer for {item}{list(body['questions'])}")

    return reply


def compose_jobs(lines, settings):
    """Build controlled dispatch inputs through the production request boundary."""
    import jev_judge as jj

    base = jj.load_question_set(settings.gate)
    assert base.ok, base
    return [
        job
        for number, line in enumerate(lines, 1)
        for job in jj.batch_jobs(line, number, settings, base.value.roles).value
    ]
