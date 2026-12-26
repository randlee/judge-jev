"""Offline enforcement: controlled targets and inputs, no outside probes or sleeps."""

import importlib.util
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

# Importing the policy does not install it: the runner must have done so first.
GUARD_DIRECTORY = Path(__file__).resolve().parents[1] / "offline"
sys.path.insert(0, str(GUARD_DIRECTORY))
import network_guard as guard


class NetworkGuard(unittest.TestCase):
    def setUp(self):
        self.assertTrue(
            guard.active(),
            "network guard absent: run python tests/run.py discover -s tests/sc-judge-jev",
        )

    def test_tcp_connect_and_connect_ex_fail_before_the_socket_operation(self):
        sock = SimpleNamespace(family=socket.AF_INET)
        for operation in ("connect", "connect_ex"):
            for host in ("203.0.113.9", "10.0.0.1", "typesafe.invalid", "0.0.0.0"):
                with self.subTest(operation=operation, host=host):
                    with mock.patch.object(guard, "_original_" + operation) as native:
                        with self.assertRaises(guard.NetworkAccessBlocked):
                            getattr(guard, operation)(sock, (host, 443))
                        native.assert_not_called()

    def test_ipv4_ipv6_and_localhost_are_allowed_without_hostname_resolution(self):
        for family, address, expected in (
            (socket.AF_INET, ("127.0.0.2", 80), ("127.0.0.2", 80)),
            (socket.AF_INET, ("LOCALHOST.", 80), ("127.0.0.1", 80)),
            (socket.AF_INET6, ("::1", 80, 0, 0), ("::1", 80, 0, 0)),
            (socket.AF_INET6, ("localhost", 80), ("::1", 80)),
            (socket.AF_INET6, ("::ffff:127.0.0.1", 80), ("::ffff:127.0.0.1", 80)),
        ):
            with self.subTest(address=address):
                sock = SimpleNamespace(family=family)
                with mock.patch.object(
                    guard, "_original_connect", return_value="connected"
                ) as native:
                    self.assertEqual(guard.connect(sock, address), "connected")
                native.assert_called_once_with(sock, expected)
        if hasattr(socket, "AF_UNIX"):
            sock = SimpleNamespace(family=socket.AF_UNIX)
            with mock.patch.object(guard, "_original_connect") as native:
                guard.connect(sock, "local.sock")
            native.assert_called_once_with(sock, "local.sock")

    def test_dns_and_datagram_audit_events_reject_outside_targets(self):
        sock = SimpleNamespace(family=socket.AF_INET)
        for operation in ("sendto", "sendmsg"):
            with mock.patch.object(guard, "_original_" + operation) as native:
                with self.assertRaises(guard.NetworkAccessBlocked):
                    if operation == "sendto":
                        guard.sendto(sock, b"data", ("typesafe.invalid", 53))
                    else:
                        guard.sendmsg(sock, [b"data"], address=("typesafe.invalid", 53))
                native.assert_not_called()
        with mock.patch.object(guard, "_original_sendto") as native:
            guard.sendto(sock, b"data", 0, ("localhost", 1234))
        native.assert_called_once_with(sock, b"data", 0, ("127.0.0.1", 1234))
        # sys.audit proves the installed hook is active without making any syscall.
        for event, arguments in (
            ("socket.connect", (sock, ("203.0.113.9", 443))),
            ("socket.sendto", (sock, ("203.0.113.9", 53))),
            ("socket.sendmsg", (sock, ("203.0.113.9", 53))),
            ("socket.getaddrinfo", ("typesafe.invalid", 443, 0, 0, 0)),
            ("socket.gethostbyname", ("typesafe.invalid",)),
            ("socket.gethostbyaddr", ("203.0.113.9",)),
            ("socket.getnameinfo", (("203.0.113.9", 443),)),
        ):
            with self.subTest(event=event):
                with self.assertRaises(guard.NetworkAccessBlocked):
                    sys.audit(event, *arguments)
        with mock.patch.object(guard, "_original_getaddrinfo") as resolver:
            with self.assertRaises(guard.NetworkAccessBlocked):
                socket.getaddrinfo("typesafe.invalid", 443)
            resolver.assert_not_called()
            socket.getaddrinfo("localhost", 443)
            self.assertEqual(resolver.call_args.args[0], "127.0.0.1")
            self.assertTrue(resolver.call_args.args[-1] & socket.AI_NUMERICHOST)

    def test_python_children_keep_the_guard_even_with_a_replaced_environment(self):
        code = """import socket,sys
import network_guard as guard
assert guard.active()
def outside_operation(*args, **kwargs):
    raise AssertionError('outside socket operation reached')
guard._original_connect_ex = outside_operation
try:
    socket.socket().connect_ex(('203.0.113.9',443))
except guard.NetworkAccessBlocked:
    print('blocked before connection')
else:
    raise AssertionError('network guard did not reject')
"""
        for flags in ([], ["-I"], ["-E"], ["-S"]):
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as home:
                result = subprocess.run(
                    [sys.executable, *flags, "-c", code],
                    env={
                        "PATH": os.defpath,
                        "HOME": home,
                        "USERPROFILE": home,
                        **{
                            k: v
                            for k, v in os.environ.items()
                            if k.upper() == "SYSTEMROOT"
                        },
                    },
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "blocked before connection\n")

    def test_broad_provider_exception_handler_does_not_swallow_the_guard(self):
        code = """import socket
import network_guard as guard
assert guard.active()
def outside_resolution(*args, **kwargs):
    raise AssertionError('outside resolver reached')
guard._original_getaddrinfo = outside_resolution
try:
    socket.getaddrinfo('typesafe.invalid',443)
except Exception:
    print('provider swallowed exception')
"""
        result = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("provider swallowed", result.stdout)
        self.assertIn("NetworkAccessBlocked", result.stderr)

    def test_sitecustomize_failure_stops_before_the_child_program(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "sitecustomize.py").write_bytes(
                (GUARD_DIRECTORY / "sitecustomize.py").read_bytes()
            )
            (root / "network_guard.py").write_text(
                "raise RuntimeError('controlled guard load failure')\n"
            )
            # Use the underlying launcher only for this controlled failed startup.
            with guard._original_popen(
                [sys.executable, "-c", "print('application ran')"],
                env={**os.environ, "PYTHONPATH": str(root)},
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            ) as child:
                stdout, stderr = child.communicate()
            self.assertEqual(child.returncode, 97)
            self.assertNotIn("application ran", stdout)
            self.assertIn("controlled guard load failure", stderr)

    def test_unguarded_discovery_fails_before_any_test_network_operation(self):
        environment = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        with guard._original_popen(
            [
                sys.executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                str(Path(__file__).parent),
                "-p",
                "test_network_guard.py",
            ],
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        ) as child:
            _, stderr = child.communicate()
        self.assertNotEqual(child.returncode, 0)
        self.assertIn("network guard absent", stderr)

    def test_real_wheel_send_is_blocked_before_native_dispatch(self):
        if importlib.util.find_spec("sc_agent") is None:
            if os.environ.get("JUDGE_JEV_REQUIRE_SITR") == "1":
                self.fail(
                    "CI requires the real sc-decidr wheel for native send guard coverage"
                )
            self.skipTest("the sc-decidr wheel is unavailable")
        import sc_agent
        import sc_agent._native as native_module

        for module in (sc_agent, native_module):
            for name in ("send", "send_batch"):
                function = getattr(module, name)
                self.assertTrue(getattr(function, "_offline_network_guard", False))
                request = {
                    "model": "jev-latest",
                    "state": "controlled input",
                    "questions": {"q": {"type": "noul"}},
                }
                payload = [request] if name == "send_batch" else request
                for target in (
                    None,
                    "https://typesafe.invalid",
                    "http://10.0.0.1",
                    "http://typesafe.invalid\\@127.0.0.1",
                    "http://127.0.0.1:bad",
                    "file://localhost/data",
                    "http://[",
                    "http://127.0.0.1\n",
                ):
                    with self.subTest(module=module.__name__, name=name, target=target):
                        options = {} if target is None else {"base_url": target}
                        with mock.patch.object(guard, "call_native") as call:
                            with self.assertRaises(guard.NetworkAccessBlocked):
                                function(payload, **options)
                            call.assert_not_called()
                with mock.patch.object(
                    guard, "call_native", return_value="local"
                ) as call:
                    self.assertEqual(
                        function(payload, base_url="http://127.0.0.1:1234"), "local"
                    )
                self.assertEqual(
                    call.call_args.args[2]["base_url"], "http://127.0.0.1:1234"
                )

                with mock.patch.object(guard, "call_native") as call:
                    function(payload, base_url="http://localhost:1234/v1")
                self.assertEqual(
                    call.call_args.args[2]["base_url"], "http://127.0.0.1:1234/v1"
                )

    def test_every_run_alias_requires_a_temporary_agent_home_before_opening(self):
        from sc_agent import decidr, _native

        for module in (decidr, _native):
            self.assertTrue(getattr(module.Run, "_offline_network_guard", False))
            for value in (None, str(Path.cwd() / "operator-cache"), "relative-cache"):
                environment = dict(os.environ)
                environment.pop("SC_AGENT_HOME", None)
                if value is not None:
                    environment["SC_AGENT_HOME"] = value
                with (
                    self.subTest(module=module.__name__, home=value),
                    tempfile.TemporaryDirectory() as home,
                ):
                    environment.update(HOME=home, USERPROFILE=home)
                    with (
                        mock.patch.dict(os.environ, environment, clear=True),
                        mock.patch.object(
                            guard.tempfile,
                            "gettempdir",
                            return_value=str(Path.cwd() / "controlled-temp-root"),
                        ),
                    ):
                        with mock.patch.object(guard, "call_native") as native:
                            with self.assertRaisesRegex(
                                guard.NetworkAccessBlocked, "SC_AGENT_HOME"
                            ):
                                module.Run(tool="guard-test", agent_role="guard-test")
                            native.assert_not_called()

    def test_run_config_dir_must_be_temporary_before_native_construction(self):
        from sc_agent import decidr, _native

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            temporary = root / "controlled-temp-root"
            home, config = temporary / "agent-home", temporary / "config"
            home.mkdir(parents=True)
            config.mkdir()
            with (
                mock.patch.dict(os.environ, {"SC_AGENT_HOME": str(home)}),
                mock.patch.object(
                    guard.tempfile, "gettempdir", return_value=str(temporary)
                ),
            ):
                for module in (decidr, _native):
                    for value in (
                        str(root / "operator-config"),
                        str(temporary),
                        "relative-config",
                        str(config / ".." / ".." / "operator-config"),
                    ):
                        with self.subTest(module=module.__name__, config=value):
                            with mock.patch.object(guard, "call_native") as native:
                                with self.assertRaisesRegex(
                                    guard.NetworkAccessBlocked, "config_dir"
                                ):
                                    module.Run(
                                        tool="guard-test",
                                        agent_role="guard-test",
                                        config_dir=value,
                                    )
                                native.assert_not_called()
                    for value in (None, str(config)):
                        with mock.patch.object(guard, "call_native") as native:
                            module.Run(
                                tool="guard-test",
                                agent_role="guard-test",
                                config_dir=value,
                            )
                            self.assertEqual(native.call_count, 1)
                            self.assertEqual(
                                native.call_args.args[2]["config_dir"], value
                            )

    def test_real_run_send_and_batch_refuse_before_native_dispatch(self):
        from sc_agent import decidr, _native

        with tempfile.TemporaryDirectory() as temporary:
            environment = {
                **os.environ,
                "HOME": temporary,
                "USERPROFILE": temporary,
                "SC_AGENT_HOME": temporary,
            }
            environment.pop("JUDGE_JEV_TEST_BASE_URL", None)
            with mock.patch.dict(os.environ, environment, clear=True):
                for module in (decidr, _native):
                    run = module.Run(
                        tool="guard-test", agent_role="guard-test", project="fixture"
                    )
                    try:
                        for method, payload in (("send", {}), ("send_batch", [{}])):
                            with self.subTest(module=module.__name__, method=method):
                                with mock.patch.object(guard, "call_native") as native:
                                    with self.assertRaises(guard.NetworkAccessBlocked):
                                        getattr(run, method)(payload)
                                    native.assert_not_called()
                    finally:
                        run.close()
                        # close ends the run; release its SQLite owner synchronously.
                        del run
                    for target in ("https://typesafe.invalid", "http://10.0.0.1"):
                        with mock.patch.object(guard, "call_native") as native:
                            with self.assertRaises(guard.NetworkAccessBlocked):
                                module.Run(
                                    tool="guard-test",
                                    agent_role="guard-test",
                                    base_url=target,
                                )
                            native.assert_not_called()

    def test_fixture_run_preserves_context_and_dispatch_arguments(self):
        constructor, run = mock.Mock(), mock.MagicMock()
        constructor._offline_network_guard = False
        constructor.return_value = run
        with tempfile.TemporaryDirectory() as temporary:
            with mock.patch.dict(
                os.environ,
                {
                    "SC_AGENT_HOME": temporary,
                    "JUDGE_JEV_TEST_BASE_URL": "http://localhost:1234/v1",
                },
            ):
                wrapped = guard.sdk_run(constructor)(tool="guard-test")
                self.assertEqual(
                    constructor.call_args.kwargs["base_url"], "http://127.0.0.1:1234/v1"
                )
                self.assertEqual(
                    constructor.call_args.kwargs["keyring_lookup"]("missing-key"), ""
                )
                with wrapped as entered:
                    self.assertIs(entered, wrapped)
                    entered.send({"request": 1}, cache=False)
                    entered.send_batch(
                        [{"request": 2}], cache=True, on_result="callback"
                    )
                run.send.assert_called_once_with({"request": 1}, cache=False)
                run.send_batch.assert_called_once_with(
                    [{"request": 2}], cache=True, on_result="callback"
                )
                run.__exit__.assert_called_once_with(None, None, None)

    def test_python_child_cannot_open_a_run_without_temporary_storage(self):
        environment = dict(os.environ)
        environment.pop("SC_AGENT_HOME", None)
        code = """from sc_agent.decidr import Run
import network_guard as guard
def reached(*args, **kwargs):
    raise AssertionError('native constructor reached')
guard.call_native = reached
try:
    Run(tool='guard-test', agent_role='guard-test')
except guard.NetworkAccessBlocked as error:
    assert 'SC_AGENT_HOME' in str(error)
    print('blocked before opening')
else:
    raise AssertionError('Run guard absent')
"""
        for flags in ([], ["-I"]):
            with self.subTest(flags=flags), tempfile.TemporaryDirectory() as home:
                result = subprocess.run(
                    [sys.executable, *flags, "-c", code],
                    env={**environment, "HOME": home, "USERPROFILE": home},
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "blocked before opening\n")


if __name__ == "__main__":
    unittest.main()
