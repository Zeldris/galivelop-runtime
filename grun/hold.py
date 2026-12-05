"""``grun hold gpu [--app A] [--timeout S] [--evict-ollama] -- <order> [args...]`` (D-22, docs/tasks/R12.2.md).

The door to the machine lock for everything that does not vendor `grun` (shell, cargo, TypeScript, Rust): it takes
`gpu` (`machine_lock.hold`, holder record with `app`), optionally unloads Ollama (D-7), runs the order as a child that
inherits the lock descriptor (invariant 3) with the same stdin, stdout and stderr, and returns the order's exit code
(invariant 18). Its own codes, only when the order was not run: `EXIT_TIMEOUT`, `EXIT_GRUN`, `EXIT_NOEXEC`,
`EXIT_NOTFOUND`, and 128+N when signal N cancelled the wait. An order killed by signal N gives 128+N too, as in a
shell; the message on stderr tells the two apart. Messages go to stderr only: stdout belongs to the order.

Signals (`FORWARD`) stay blocked in this process and are taken with `sigtimedwait` (Linux). While waiting or
unloading they cancel; while the order runs they are forwarded to it, except those the kernel generated (Ctrl-C,
Ctrl-\\, a terminal hangup: ``si_code == SI_KERNEL``), which already reached the order because it is in the same
process group. The order starts with the signal mask grun hold started with. If this process is killed with SIGKILL, the order keeps
running and keeps `gpu`."""
from __future__ import annotations

import argparse
import contextlib
import math
import os
import signal
import subprocess
import sys
import time

from . import i18n, machine_lock, ollama
from .errors import GrunError

EXIT_TIMEOUT = 75  # the same as the `flock -E 75` recipe of grun.lock/1
EXIT_GRUN = 125  # grun failed: bad usage, unknown resource, lock unavailable, Ollama that keeps its models
EXIT_NOEXEC = 126  # the order exists but cannot be executed
EXIT_NOTFOUND = 127  # the order is not found
RESOURCES = ("gpu",)  # more with R12.4
FORWARD = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT)
SI_KERNEL = 0x80  # Linux: a signal the kernel generated (from the terminal), not sent by a process
EVICT_WAIT_S = 15.0


class _Usage(Exception):
    """Bad command line; the message says why."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise _Usage(message)


def _say(key, lang, **params) -> None:
    try:
        print("grun hold: " + i18n.t(key, lang, **params), file=sys.stderr, flush=True)
    except Exception:  # a closed stderr must not change the exit code
        pass


def _parse(argv, lang):
    """(args, order) or `_Usage`. Everything after the first ``--`` is the order, untouched."""
    if "--" not in argv:
        raise _Usage(i18n.t("hold.no_order", lang))
    cut = argv.index("--")
    own, order = argv[:cut], argv[cut + 1:]
    if not order:
        raise _Usage(i18n.t("hold.no_order", lang))
    parser = _Parser(prog="grun hold", add_help=False)
    parser.add_argument("resources")
    parser.add_argument("--app")
    parser.add_argument("--timeout")
    parser.add_argument("--evict-ollama", action="store_true")
    parser.add_argument("--lang")
    args = parser.parse_args(own)
    names = [n for n in args.resources.split(",") if n]
    unknown = [n for n in names if n not in RESOURCES]
    if unknown or not names:
        raise _Usage(i18n.t("error.hold.unknown_resource", lang, resource=args.resources,
                            known=", ".join(RESOURCES)))
    if args.timeout is not None:
        try:
            # float() reads a decimal point whatever the locale; a comma is refused
            value = float(args.timeout) if all(c in "0123456789.+-eE" for c in args.timeout) else None
        except ValueError:
            value = None
        if value is None or not math.isfinite(value) or value < 0:
            raise _Usage(i18n.t("error.hold.bad_timeout", lang, value=args.timeout))
        args.timeout, args.timeout_text = value, args.timeout
    return args, order


def _holder_text(lang) -> str:
    record = machine_lock.holder()
    if not record:
        return i18n.t("hold.holder_unknown", lang)
    return i18n.t("hold.holder", lang, app=record.get("app"), pid=record.get("pid"))


class _Signals:
    """The signals of `FORWARD`, blocked and taken by polling. `got` is the first one that cancelled a wait."""

    def __init__(self):
        self.got = None

    def poll(self, timeout: float = 0.0):
        """The siginfo of a pending signal of `FORWARD` or SIGCHLD, waiting up to `timeout` s; else ``None``."""
        return signal.sigtimedwait(FORWARD + (signal.SIGCHLD,), timeout)

    def cancelled(self) -> bool:
        """Has a signal of `FORWARD` arrived (it cancels a wait)? SIGCHLD is not a cancel: nothing runs yet."""
        while self.got is None:
            info = self.poll()
            if info is None:
                return False
            if info.si_signo != signal.SIGCHLD:
                self.got = info.si_signo
        return True


@contextlib.contextmanager
def _blocked():
    """`FORWARD` and SIGCHLD blocked for the block, which gets the mask from before; it is restored after it."""
    old = signal.pthread_sigmask(signal.SIG_BLOCK, FORWARD + (signal.SIGCHLD,))
    try:
        yield old
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, old)


def _run(order, sigs: _Signals, mask, lang) -> int:
    """Start the order with the lock descriptors and the signal `mask` grun hold started with (set in the child
    between fork and exec), forward the signals a process sent us, return its code."""
    try:
        child = subprocess.Popen(order, pass_fds=machine_lock.held_fds(),
                                 preexec_fn=lambda: signal.pthread_sigmask(signal.SIG_SETMASK, mask))
    except FileNotFoundError:
        _say("hold.not_found", lang, order=order[0])
        return EXIT_NOTFOUND
    except OSError as exc:  # EACCES, ENOEXEC, a folder...
        _say("hold.not_executable", lang, order=order[0], reason=exc.strerror or str(exc))
        return EXIT_NOEXEC
    while True:
        code = child.poll()
        if code is not None:
            return 128 - code if code < 0 else code
        info = sigs.poll(1.0)  # SIGCHLD wakes it as soon as the order exits
        if info is not None and info.si_signo != signal.SIGCHLD and info.si_code != SI_KERNEL:
            try:
                child.send_signal(info.si_signo)
            except OSError:
                pass


def main(argv=None) -> int:
    """``grun hold ...``: the exit code of the order, or one of grun's when it was not run."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv in (["-h"], ["--help"]):
        print(i18n.t("hold.help", None))
        return 0
    try:
        args, order = _parse(argv, None)
    except _Usage as exc:
        _say("hold.usage", None, reason=str(exc))
        return EXIT_GRUN
    lang = i18n.normalise(args.lang) if args.lang else None
    sigs = _Signals()
    deadline = None if args.timeout is None else time.monotonic() + args.timeout

    def should_cancel():  # a signal first: with both, the signal is the reason
        return sigs.cancelled() or (deadline is not None and time.monotonic() >= deadline)

    def on_wait():
        if args.timeout != 0:
            _say("hold.waiting", lang, resource="gpu", holder=_holder_text(lang))

    with _blocked() as mask:
        try:
            with machine_lock.hold(should_cancel, on_wait, app=args.app):
                if args.evict_ollama:
                    evicted = ollama.evict({}, sigs.cancelled, wait_s=EVICT_WAIT_S, poll_s=min(1.0, EVICT_WAIT_S))
                    if evicted:
                        _say("hold.evicted", lang, models=", ".join(evicted))
                if sigs.cancelled():
                    raise machine_lock.WaitCancelled()
                return _run(order, sigs, mask, lang)
        except machine_lock.WaitCancelled:
            if sigs.got is None:  # not a signal: the deadline
                _say("hold.timeout", lang, resource="gpu", timeout=args.timeout_text)
                return EXIT_TIMEOUT
            _say("hold.cancelled", lang, signal=signal.Signals(sigs.got).name)
            return 128 + sigs.got
        except GrunError as exc:
            _say("hold.failed", lang, message=exc.message(lang))
            return EXIT_GRUN
