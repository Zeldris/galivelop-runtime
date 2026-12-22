"""``gvrun quota take|block|status`` (docs/tasks/R13.1.md point 9, `docs/protocol/gvrun.quota.1.md`): the command line
of `gvrun.quota` for applications that are not Python.

Exit codes, the contract: 0 done (granted, blocked, read), `EXIT_EXHAUSTED` (75, the same as ``gvrun hold
--timeout``) when ``take`` finds the quota exhausted or blocked, `EXIT_GVRUN` (125) for any other failure of `gvrun`,
bad usage and unexpected errors (``quota.internal``) included, and 128+N when signal N (SIGINT, SIGTERM, SIGHUP)
cancels a ``--wait`` (a Ctrl-C outside a wait too: ``quota.interrupted``, 130). With ``--json`` stdout gets exactly
one JSON object in all those cases (`docs/protocol/gvrun.quota.1.md` says when it gets none); without it, messages go to stderr and only the text of ``status`` (and a
short line for ``take`` and ``block``) to stdout. ``status`` is a pure read (D-15): it creates nothing."""
from __future__ import annotations

import argparse
import contextlib
import math
import os
import signal
import sys

from . import doctor, hold, i18n, quota
from .errors import GvrunError

EXIT_OK = 0
EXIT_EXHAUSTED = 75
EXIT_GVRUN = 125
CANCEL_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise GvrunError("quota.usage", reason=message)


def _parser() -> _Parser:
    parser = _Parser(prog="gvrun quota", add_help=False)
    sub = parser.add_subparsers(dest="command", parser_class=_Parser)
    sub.required = True
    take = sub.add_parser("take", add_help=False)
    take.add_argument("name")
    take.add_argument("--tokens", default="0")
    take.add_argument("--wait", default="0")
    take.add_argument("--app")
    block = sub.add_parser("block", add_help=False)
    block.add_argument("name")
    block.add_argument("--for", dest="seconds", required=True)
    status = sub.add_parser("status", add_help=False)
    status.add_argument("name", nargs="?")
    for each in (take, block, status):
        each.add_argument("--json", action="store_true")
        each.add_argument("--lang")
    return parser


def _integer(text: str, argument: str, low: int, high: int) -> int:
    """`text` as a decimal integer from `low` to `high`, else ``quota.usage``."""
    if text.isascii() and text.isdigit() and len(text) <= 16 and low <= int(text) <= high:
        return int(text)
    raise GvrunError("quota.usage", reason=i18n.t("quota.bad_number", None, argument=argument, value=text))


def _seconds(text: str) -> float:
    """``--wait``: non-negative finite seconds, with a decimal point whatever the locale; else ``quota.usage``."""
    value = None
    if text and len(text) <= 32 and all(c in "0123456789.+eE" for c in text):
        try:
            value = float(text)
        except ValueError:
            value = None
    if value is None or not math.isfinite(value) or not 0 <= value <= quota.MAX_COUNT:
        raise GvrunError("quota.usage", reason=i18n.t("quota.bad_number", None, argument="--wait", value=text))
    return value


def _error(exc: GvrunError, lang) -> dict:
    return {"code": exc.code, "message": exc.message(lang), "params": exc.params}


def _out(text: str) -> None:
    try:
        print(text, flush=True)
    except Exception:  # a closed stdout must not change the exit code
        _discard_stdout()


def _discard_stdout() -> None:
    """Point the descriptor of stdout at ``os.devnull``: what is still buffered would fail again when Python flushes
    it on exit, and the exit code would become 120."""
    with contextlib.suppress(Exception):
        null = os.open(os.devnull, os.O_WRONLY)
        try:
            os.dup2(null, sys.stdout.fileno())
        finally:
            os.close(null)


def _say(text: str) -> None:
    with contextlib.suppress(Exception):
        print("gvrun quota: " + text, file=sys.stderr, flush=True)


@contextlib.contextmanager
def _cancellable():
    """Signals of `CANCEL_SIGNALS` cancel a wait instead of killing the process (so the wait record is removed):
    yields a list that holds the first one received."""
    got = []
    previous = {}

    def handler(signo, frame):
        if not got:
            got.append(signo)

    try:
        for signo in CANCEL_SIGNALS:
            previous[signo] = signal.signal(signo, handler)
        yield got
    finally:
        for signo, old in previous.items():
            signal.signal(signo, old)


def _take(args, lang):
    tokens = _integer(args.tokens, "--tokens", 0, quota.MAX_MAX)
    wait = _seconds(args.wait)
    with _cancellable() as got:
        try:
            result = quota.take(args.name, tokens=tokens, wait=wait, should_cancel=lambda: bool(got), app=args.app)
        except quota.WaitCancelled:
            signo = got[0] if got else signal.SIGINT
            exc = GvrunError("quota.cancelled", name=args.name, signal=signal.Signals(signo).name)
            return 128 + signo, {"granted": False, "name": args.name, "error": _error(exc, lang),
                                 "retry_after": None, "reason": None}, exc.message(lang), True
    report = {"granted": True, "name": result["name"], "spent": result["spent"], "retry_after": None,
              "reason": None}
    return EXIT_OK, report, i18n.t("quota.granted", lang, name=result["name"], tokens=tokens), False


def _block(args, lang):
    seconds = _integer(args.seconds, "--for", 1, quota.MAX_BLOCK)
    result = quota.block(args.name, seconds)
    return EXIT_OK, result, i18n.t("quota.blocked", lang, name=result["name"],
                                   until=result["blocked_until"]), False


def _status(args, lang):
    report = quota.status(args.name)
    report = {"quotas": report["quotas"], "warnings": warnings(report)}
    return EXIT_OK, report, render(report["quotas"], report["warnings"], lang), False


def warnings(report) -> list:
    """The warnings of `quota.status` with the code of their text (``status.<code>``)."""
    return [{"code": "status." + w["code"], "params": w["params"]} for w in report["warnings"]]


def quota_lines(quotas, t) -> list:
    """One line per quota, one per limit, one per wait (``waits``, when there), one for a block. `t` makes every
    value printable."""
    lines = []
    for name, q in quotas.items():
        lines.append(t("status.quota", name=name, requests=q["spent"]["requests"], tokens=q["spent"]["tokens"]))
        for limit in q["limits"]:
            reset = limit["reset"]
            window = "%d s" % limit["window"] if reset is None else "%s %s" % (reset["at"], reset["tz"])
            lines.append(t("status.quota_limit_stale" if limit["stale"] else "status.quota_limit",
                           unit=limit["unit"], used=limit["used"], max=limit["max"], window=window,
                           checked=limit["checked"], days=quota.STALE_DAYS))
        if q["blocked_until"] is not None:
            lines.append(t("status.quota_blocked", until=q["blocked_until"]))
        for w in q.get("waits", ()):
            q_ = lambda v: "?" if v is None else v
            lines.append(t("status.wait", resource=w["resource"], app=q_(w.get("app")), entry=q_(w.get("entry")),
                           pid=q_(w.get("pid")), since=q_(w.get("since"))))
    return lines


def render(quotas, found, lang=None) -> str:
    lang = lang or i18n.default_lang()
    t = lambda key, **params: i18n.t(key, lang, **{k: doctor._plain(v) for k, v in params.items()})
    lines = quota_lines(quotas, t) or [t("status.quota_none")]
    if found:
        lines.append(t("status.warnings"))
        lines += ["- " + t(w["code"], **w["params"]) for w in found]
    return "\n".join(lines)


def main(argv=None) -> int:
    """``python -m gvrun quota ...``: see the module for the exit codes."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv in ([], ["-h"], ["--help"]):
        _out(i18n.t("quota.help", None, max=quota.MAX_BLOCK))
        return EXIT_OK if argv else EXIT_GVRUN
    as_json = "--json" in argv[:argv.index("--")] if "--" in argv else "--json" in argv
    lang = None
    name = None
    try:
        args = _parser().parse_args(argv)
        as_json = args.json
        lang = i18n.normalise(args.lang) if args.lang else None
        name = args.name
        code, report, text, failed = {"take": _take, "block": _block, "status": _status}[args.command](args, lang)
    except (Exception, KeyboardInterrupt) as caught:
        code = EXIT_GVRUN
        if isinstance(caught, GvrunError):
            exc = caught
            if exc.code == "quota.exhausted":
                code = EXIT_EXHAUSTED
        elif isinstance(caught, KeyboardInterrupt):
            exc, code = GvrunError("quota.interrupted"), 128 + signal.SIGINT
        else:
            exc = GvrunError("quota.internal", reason="%s: %s" % (type(caught).__name__, caught))
        report = {"error": _error(exc, lang)}
        if argv[0] not in ("block", "status"):  # take, and anything that is not a command: take's shape
            report = {"granted": False, "name": name, "error": report["error"],
                      "retry_after": exc.params.get("retry_after"),
                      "reason": exc.params.get("reason") if exc.code == "quota.exhausted" else None}
        text, failed = exc.message(lang), True
    if as_json:
        _out(doctor._json(report))
    elif failed:
        _say(text)
    else:
        _out(text)
    if code > 128 and code - 128 in CANCEL_SIGNALS:  # cancelled or interrupted by a signal: die by it, as `gvrun hold` does
        hold._die_by(signal.Signals(code - 128))
    return code
