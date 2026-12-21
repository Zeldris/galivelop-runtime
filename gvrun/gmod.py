"""The machine's hardware as ``gmod detect --json`` describes it (galivelop-models), for `gvrun doctor` (R13.8).

The command is the ``gmod`` of the ``PATH``: it is not vendored and its schema is not copied; only the fields below
are checked, of ``gmod.machine/0`` alone, which is provisional. It only describes hardware: the limits stay those
of `profile` (D-12)."""
from __future__ import annotations

import json
import os
import selectors
import shutil
import signal
import subprocess
import time

COMMAND = "gmod"
SCHEMA = "gmod.machine/0"
TIMEOUT_S = 15.0  # longer than the 10 s gmod gives nvidia-smi: a hung driver still leaves a profile
MAX_BYTES = 1024 * 1024
MAX_SHOWN = 80  # of a foreign schema name in a warning
COMPUTE_APIS = ("cuda", "rocm", "vulkan", "metal", "cpu")
SYSTEMS = ("linux", "windows", "macos")


class _Unusable(Exception):
    """Why the answer of ``gmod`` is not a profile: the ``doctor.gmod_<code>`` warning and its params."""

    def __init__(self, code, **params):
        super().__init__(code)
        self.warning = {"code": "doctor.gmod_" + code, "params": params}


def _run(path: str, timeout: float) -> bytes:
    """The stdout of ``<path> detect --json``. The command leads its own process group, which is killed if it does
    not end within `timeout` seconds or writes more than `MAX_BYTES` (its children would keep the pipe open)."""
    deadline = time.monotonic() + timeout
    try:
        proc = subprocess.Popen([path, "detect", "--json"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as exc:
        raise _Unusable("not_run", path=path, error=exc.strerror or str(exc)) from None
    out = bytearray()
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(proc.stdout, selectors.EVENT_READ)
            while True:
                left = deadline - time.monotonic()
                if left <= 0 or not selector.select(left):
                    raise _Unusable("timeout", seconds=timeout)
                chunk = os.read(proc.stdout.fileno(), 65536)
                if not chunk:
                    break
                out += chunk
                if len(out) > MAX_BYTES:
                    raise _Unusable("too_big", bytes=MAX_BYTES)
        try:
            code = proc.wait(max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            raise _Unusable("timeout", seconds=timeout) from None
        if code != 0:
            raise _Unusable("exit", status=code)
        return bytes(out)
    finally:
        if proc.returncode != 0:  # not ended well: nothing of its group stays alive
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:  # the group is already gone
                pass
        proc.wait()
        proc.stdout.close()


def _need(ok: bool, field: str) -> None:
    if not ok:
        raise _Unusable("field", field=field)


def _count(value) -> bool:
    return type(value) is int and value >= 1  # a bool is not a number


def _name(value) -> bool:
    return isinstance(value, str) and value != ""


def _fields(obj, where: str, checks) -> dict:
    """The fields of `checks` (``(name, check)``) of the object `obj`, each present and passing its check; other
    fields are left out."""
    _need(isinstance(obj, dict), where)
    for name, check in checks:
        _need(name in obj and check(obj[name]), "%s.%s" % (where, name) if where else name)
    return {name: obj[name] for name, _ in checks}


def _profile(raw: bytes) -> dict:
    """The checked profile in the answer `raw`."""
    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):  # not UTF-8, not JSON, too deep
        data = None
    if not isinstance(data, dict):
        raise _Unusable("not_json")
    schema = data.get("schema")
    _need(isinstance(schema, str), "schema")
    if schema != SCHEMA:
        raise _Unusable("schema", schema=schema[:MAX_SHOWN], expected=SCHEMA)
    profile = _fields(data, "", (
        ("schema", _name),
        ("cpu", lambda v: v is None or isinstance(v, dict)),
        ("ramMiB", lambda v: v is None or _count(v)),
        ("gpus", lambda v: isinstance(v, list)),
        ("computeApis", lambda v: isinstance(v, list) and all(api in COMPUTE_APIS for api in v)),
        ("os", lambda v: v is None or v in SYSTEMS)))
    if profile["cpu"] is not None:
        profile["cpu"] = _fields(profile["cpu"], "cpu", (
            ("model", lambda v: v is None or _name(v)),
            ("cores", lambda v: v is None or _count(v)),
            ("threads", _count)))
    profile["gpus"] = [_fields(gpu, "gpus[%d]" % i, (
        ("name", _name),
        ("vendor", lambda v: v is None or isinstance(v, str)),
        ("integrated", lambda v: isinstance(v, bool)),
        ("vramMiB", lambda v: v is None or _count(v)),
        ("sharedMemory", lambda v: isinstance(v, bool)))) for i, gpu in enumerate(profile["gpus"])]
    return profile


def detect() -> tuple:
    """``(hardware, warnings)``: ``hardware`` is ``{"found", "path", "profile"}``, with ``profile`` ``None`` when
    there is no ``gmod`` in the ``PATH`` (no warning) or it cannot be used (one warning). Never an exception for what
    ``gmod`` does."""
    path = shutil.which(COMMAND)
    hardware = {"found": path is not None, "path": path, "profile": None}
    if path is None:
        return hardware, []
    try:
        hardware["profile"] = _profile(_run(path, TIMEOUT_S))
    except _Unusable as exc:
        return hardware, [exc.warning]
    return hardware, []
