"""Fail offline tests before outbound Python sockets or the pinned native SDK send.

Loaded by tests/run.py and by sitecustomize in child interpreters. Dependency
installation and explicitly invoked live integration runners do not load it.
"""

from __future__ import annotations

import functools
import importlib.machinery
import ipaddress
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

DIRECTORY = Path(__file__).resolve().parent
CHILD = DIRECTORY / "python_child.py"
_installed = False
_original_popen = subprocess.Popen
_original_getaddrinfo = socket.getaddrinfo
_original_getnameinfo = socket.getnameinfo
_original_connect = socket.socket.connect
_original_connect_ex = socket.socket.connect_ex
_original_sendto = socket.socket.sendto
_original_sendmsg = getattr(socket.socket, "sendmsg", None)


class NetworkAccessBlocked(BaseException):
    """Escape broad provider Exception handlers so an attempted request fails tests."""


def loopback(host):
    if isinstance(host, bytes):
        host = host.decode("ascii", errors="replace")
    if not isinstance(host, str):
        return False
    if host.lower().rstrip(".") == "localhost":
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    mapped = getattr(address, "ipv4_mapped", None)
    return address.is_loopback or bool(mapped and mapped.is_loopback)


def check_host(host, operation):
    if not loopback(host):
        raise NetworkAccessBlocked(
            f"offline test blocked {operation} to non-loopback host {host!r}"
        )


def local_address(sock, address, operation):
    if sock.family == getattr(socket, "AF_UNIX", None):
        return address
    if not isinstance(address, tuple) or not address:
        raise NetworkAccessBlocked(f"offline test blocked {operation}: {address!r}")
    check_host(address[0], operation)
    host = address[0].decode("ascii") if isinstance(address[0], bytes) else address[0]
    if host.lower().rstrip(".") == "localhost":
        host = "::1" if sock.family == socket.AF_INET6 else "127.0.0.1"
    return (host, *address[1:])


def connect(sock, address):
    return _original_connect(sock, local_address(sock, address, "socket.connect"))


def connect_ex(sock, address):
    return _original_connect_ex(sock, local_address(sock, address, "socket.connect_ex"))


def sendto(sock, data, *args):
    address = local_address(sock, args[-1], "socket.sendto")
    return _original_sendto(sock, data, *args[:-1], address)


def sendmsg(sock, buffers, ancdata=(), flags=0, address=None):
    if address is not None:
        address = local_address(sock, address, "socket.sendmsg")
    return _original_sendmsg(sock, buffers, ancdata, flags, address)


def audit(event, args):
    if event in ("socket.connect", "socket.sendto", "socket.sendmsg"):
        sock, address = args
        if sock.family == getattr(socket, "AF_UNIX", None):
            return
        if address is None and event == "socket.sendmsg":
            return  # Already-connected sockets were checked by socket.connect.
        if not isinstance(address, tuple) or not address:
            raise NetworkAccessBlocked(f"offline test blocked {event}: {address!r}")
        check_host(address[0], event)
    elif event in (
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.gethostbyaddr",
    ):
        if args[0] is not None:
            check_host(args[0], event)
    elif event == "socket.getnameinfo":
        check_host(args[0][0], event)


def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    if host is not None:
        check_host(host, "DNS lookup")
        if isinstance(host, bytes):
            host = host.decode("ascii")
        if host.lower().rstrip(".") == "localhost":
            host = "::1" if family == socket.AF_INET6 else "127.0.0.1"
        flags |= socket.AI_NUMERICHOST
    return _original_getaddrinfo(host, port, family, type, proto, flags)


def gethostbyname(host):
    check_host(host, "socket.gethostbyname")
    if isinstance(host, bytes):
        host = host.decode("ascii")
    if host.lower().rstrip(".") == "localhost":
        return "127.0.0.1"
    address = ipaddress.ip_address(host)
    if address.version != 4:
        raise socket.gaierror(socket.EAI_FAMILY, "expected an IPv4 loopback address")
    return str(address)


def gethostbyname_ex(host):
    return ("localhost", [], [gethostbyname(host)])


def gethostbyaddr(host):
    check_host(host, "socket.gethostbyaddr")
    return ("localhost", [], [host])


def getnameinfo(address, flags):
    check_host(address[0], "socket.getnameinfo")
    host = address[0]
    if host.lower().rstrip(".") == "localhost":
        host = "::1" if len(address) == 4 else "127.0.0.1"
    return _original_getnameinfo(
        (host, *address[1:]), flags | socket.NI_NUMERICHOST | socket.NI_NUMERICSERV
    )


def child_environment(environment=None):
    result = dict(os.environ if environment is None else environment)
    paths = result.get("PYTHONPATH", "").split(os.pathsep)
    result["PYTHONPATH"] = os.pathsep.join(
        [str(DIRECTORY), *[p for p in paths if p and p != str(DIRECTORY)]]
    )
    return result


def child_command(command):
    """Keep isolated Python's flags, but explicitly install the test bootstrap."""
    if not isinstance(command, (list, tuple)) or len(command) < 2:
        return command
    name = Path(os.fsdecode(command[0])).name.lower()
    if not (
        name.startswith("python")
        or Path(os.fsdecode(command[0])) == Path(sys.executable)
    ):
        return command
    position, isolated = 1, False
    while position < len(command):
        option = command[position]
        if option in ("-I", "-E", "-S"):
            isolated = True
        if option in ("-c", "-m") or not str(option).startswith("-"):
            break
        position += 2 if option in ("-X", "-W") else 1
    if isolated and position < len(command) and command[position] != str(CHILD):
        return [*command[:position], str(CHILD), *command[position:]]
    return command


class GuardedPopen(_original_popen):
    def __init__(self, *args, **kwargs):
        arguments = list(args)
        if arguments:
            arguments[0] = child_command(arguments[0])
        elif "args" in kwargs:
            kwargs["args"] = child_command(kwargs["args"])
        if len(arguments) > 10:
            arguments[10] = child_environment(arguments[10])
        else:
            kwargs["env"] = child_environment(kwargs.get("env"))
        super().__init__(*arguments, **kwargs)


def call_native(function, args, kwargs):
    return function(*args, **kwargs)


def local_base_url(base):
    try:
        parsed = urlsplit(base) if isinstance(base, str) else None
        if parsed is not None:
            # Avoid Python/Rust URL-parser disagreements (notably backslashes).
            valid = (
                parsed.scheme in ("http", "https")
                and not any(ord(c) <= 32 or c == "\\" for c in base)
                and parsed.username is None
                and parsed.password is None
            )
            _ = parsed.port
            if not valid:
                parsed = None
    except ValueError:
        parsed = None
    host = parsed.hostname if parsed is not None else None
    check_host(host, "sc-agent native send (supply an explicit loopback base_url)")
    if host.lower().rstrip(".") == "localhost":
        authority = "127.0.0.1" + (f":{parsed.port}" if parsed.port else "")
        return parsed._replace(netloc=authority).geturl()
    return base


def check_temporary_path(value, label):
    """Refuse operator storage/configuration before the native constructor reads it."""
    if value:
        path = Path(value)
        temporary = Path(tempfile.gettempdir()).resolve()
        if (
            path.is_absolute()
            and path.resolve().is_relative_to(temporary)
            and path.resolve() != temporary
        ):
            return
    raise NetworkAccessBlocked(
        f"offline test Run requires {label} in a temporary folder; use the Loopback fixture"
    )


def check_agent_home():
    """A Run may open SQLite before sending; never let it reach the user's cache."""
    check_temporary_path(os.environ.get("SC_AGENT_HOME"), "SC_AGENT_HOME")


class GuardedRun:
    """Keep native Run state while checking both native dispatch entry points."""

    def __init__(self, run, base_url):
        self._run, self._base_url = run, base_url

    def __getattr__(self, name):
        return getattr(self._run, name)

    def __enter__(self):
        self._run.__enter__()
        return self

    def __exit__(self, *args):
        return self._run.__exit__(*args)

    def send(self, *args, **kwargs):
        check_agent_home()
        local_base_url(self._base_url)
        return call_native(self._run.send, args, kwargs)

    def send_batch(self, *args, **kwargs):
        check_agent_home()
        local_base_url(self._base_url)
        return call_native(self._run.send_batch, args, kwargs)


def sdk_run(constructor):
    if getattr(constructor, "_offline_network_guard", False):
        return constructor

    @functools.wraps(constructor)
    def guarded(*args, **kwargs):
        check_agent_home()
        if kwargs.get("config_dir") is not None:
            check_temporary_path(kwargs["config_dir"], "config_dir")
        base = kwargs.get("base_url") or os.environ.get("JUDGE_JEV_TEST_BASE_URL")
        if base is not None:
            kwargs["base_url"] = base = local_base_url(base)
        # Tests supply keys through their temporary config/environment. A missing
        # key must never fall through to the operator's credential store.
        kwargs.setdefault("keyring_lookup", lambda _name: "")
        return GuardedRun(call_native(constructor, args, kwargs), base)

    guarded._offline_network_guard = True
    return guarded


def sdk_send(function):
    if getattr(function, "_offline_network_guard", False):
        return function

    @functools.wraps(function)
    def guarded(*args, **kwargs):
        kwargs["base_url"] = local_base_url(kwargs.get("base_url"))
        return call_native(function, args, kwargs)

    guarded._offline_network_guard = True
    return guarded


def guard_sdk(module):
    for name in () if module.__name__ == "sc_agent.decidr" else ("send", "send_batch"):
        function = getattr(module, name, None)
        if not callable(function):
            raise NetworkAccessBlocked(
                f"offline SDK guard cannot find {module.__name__}.{name}"
            )
        setattr(module, name, sdk_send(function))
    if hasattr(module, "Run"):
        module.Run = sdk_run(module.Run)


class SDKLoader:
    def __init__(self, original):
        self.original = original

    def create_module(self, spec):
        return self.original.create_module(spec)

    def __getattr__(self, name):
        return getattr(self.original, name)

    def exec_module(self, module):
        self.original.exec_module(module)
        guard_sdk(module)


class SDKFinder:
    def find_spec(self, fullname, path=None, target=None):
        if fullname not in ("sc_agent", "sc_agent._native", "sc_agent.decidr"):
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path, target)
        if spec is not None and spec.loader is not None:
            spec.loader = SDKLoader(spec.loader)
        return spec


def install():
    global _installed
    if _installed:
        return
    sys.addaudithook(audit)
    socket.getaddrinfo = getaddrinfo
    socket.gethostbyname = gethostbyname
    socket.gethostbyname_ex = gethostbyname_ex
    socket.gethostbyaddr = gethostbyaddr
    socket.getnameinfo = getnameinfo
    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex
    socket.socket.sendto = sendto
    if _original_sendmsg is not None:
        socket.socket.sendmsg = sendmsg
    subprocess.Popen = GuardedPopen
    sys.meta_path.insert(0, SDKFinder())
    for name in ("sc_agent._native", "sc_agent", "sc_agent.decidr"):
        if name in sys.modules:
            guard_sdk(sys.modules[name])
    os.environ.update(child_environment())
    _installed = True


def active():
    return (
        _installed
        and socket.getaddrinfo is getaddrinfo
        and socket.socket.connect is connect
        and socket.socket.connect_ex is connect_ex
        and socket.socket.sendto is sendto
        and subprocess.Popen is GuardedPopen
    )
