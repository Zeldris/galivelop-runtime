"""`grun status`: who is on the machine, who waits, in which port, and what Ollama has loaded (D-23, DDD §9.2).

`collect` is a pure read, like `grun doctor` (D-15): it creates no file or folder and takes no lock. It only reports;
the exit code is 0 when it could read (the warnings are in the output; `doctor` is the one that exits 1 for them)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import doctor, i18n, machine_lock, ollama, paths, registry

SCHEMA = "grun.status/0"
TIMEOUT_S = 2.0


def _int(value, low=1, high=2 ** 31 - 1):
    """`value` if it is an integer in range (not a bool), else ``None``."""
    return value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else None


def _text(value):
    return value if isinstance(value, str) else None


def _data(value):
    """The data folder of a record if it is an absolute path without NUL, else ``None``."""
    return value if isinstance(value, str) and os.path.isabs(value) and "\x00" not in value else None


def _queue(data):
    """The queue counters of an application's data folder, or ``None`` without folder (read without lock)."""
    data = _data(data)
    if data is None:
        return None
    exists, entries, error = doctor._read_queue(paths.queue_path(Path(data)))
    counts = {}
    for entry in entries or ():
        counts[entry["state"]] = counts.get(entry["state"], 0) + 1
    return {"exists": exists, "readable": error is None, "counts": counts}


def _ollama() -> dict:
    url = os.environ.get(ollama.URL_ENV) or ollama.DEFAULT_URL
    try:
        url = ollama.check_local(url)  # invariant 11: never ask a host that is not local
        ollama._request(url, "/api/ps", timeout=TIMEOUT_S)
    except Exception:  # not local, refused, timeout, bad answer: not reachable, never an exception
        return {"url": url, "reachable": False, "loaded": []}
    return {"url": url, "reachable": True, "loaded": ollama.loaded(url, TIMEOUT_S)}


def collect() -> dict:
    """The ``grun.status/0`` report. A pure read (see the module)."""
    busy = machine_lock.busy()
    holder = (machine_lock.holder() or {}) if busy else {}
    waits = []
    for item in registry.waits():
        w = item["record"]
        if item["alive"] and w.get("resource") == "gpu":
            entry = w.get("entry")
            waits.append({"app": _text(w.get("app")), "pid": w["pid"], "resource": "gpu", "since": _text(w.get("since")),
                          "entry": entry if isinstance(entry, str) or _int(entry, -2 ** 53, 2 ** 53) is not None
                          else None})
    apps = []
    for item in registry.records():
        record = item["record"]
        if not item["alive"]:
            continue
        if not isinstance(record.get("app"), str):
            continue
        roles = record.get("roles")
        apps.append({"app": record["app"], "pid": record["pid"],
                     "roles": [r for r in roles if r in registry.ROLES] if isinstance(roles, list) else [],
                     "port": registry._port(record.get("port")), "data": _data(record.get("data")),
                     "since": _text(record.get("since")), "queue": _queue(record.get("data"))})
    warnings = [{"code": "status." + f["code"], "params": f["params"]} for f in registry.findings()]
    return {"schema": SCHEMA, "resources": {"gpu": {"busy": busy, "holder": holder, "waits": waits}},
            "apps": apps, "ollama": _ollama(), "warnings": warnings}


def render(report: dict, lang: str | None = None) -> str:
    """The report as readable text in `lang` (default: the environment's), every value made printable."""
    lang = lang or i18n.default_lang()
    t = lambda key, **params: i18n.t(key, lang, **{k: doctor._plain(v) for k, v in params.items()})
    q = lambda v: "?" if v is None else v
    lines = [t("status.title")]
    gpu = report["resources"]["gpu"]
    if gpu["busy"] is None:
        lines.append(t("status.gpu_unknown"))
    elif not gpu["busy"]:
        lines.append(t("status.gpu_free"))
    elif gpu["holder"]:
        h = gpu["holder"]
        lines.append(t("status.gpu_busy", app=q(h.get("app")), entry=q(h.get("entry")), pid=q(h.get("pid")),
                       since=q(h.get("since"))))
    else:
        lines.append(t("status.gpu_busy_unknown"))
    for w in gpu["waits"]:
        lines.append(t("status.wait", resource=q(w.get("resource")), app=q(w.get("app")), entry=q(w.get("entry")),
                       pid=q(w.get("pid")), since=q(w.get("since"))))
    if not report["apps"]:
        lines.append(t("status.apps_none"))
    for a in report["apps"]:
        roles = a["roles"] if isinstance(a["roles"], list) else []
        lines.append(t("status.app", app=q(a["app"]), pid=q(a["pid"]), roles=", ".join(map(str, roles)) or "-",
                       port=q(a["port"]) if a["port"] is not None else "-",
                       data=q(a["data"]) if a["data"] is not None else "-"))
        queue = a["queue"]
        if queue and queue["readable"]:
            counts = ", ".join("%s %d" % (s, queue["counts"][s]) for s in doctor.STATES if s in queue["counts"])
            lines.append(t("status.app_queue", counts=counts or t("status.empty")))
    o = report["ollama"]
    if o["reachable"]:
        lines.append(t("status.ollama_up", url=o["url"], models=", ".join(o["loaded"]) or t("status.none")))
    else:
        lines.append(t("status.ollama_down", url=o["url"]))
    if report["warnings"]:
        lines.append(t("status.warnings"))
        lines += ["- " + t(w["code"], **w["params"]) for w in report["warnings"]]
    else:
        lines.append(t("status.ok"))
    return "\n".join(lines)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("%s: error: %s\n" % (self.prog, message))
        raise SystemExit(2)


def main(argv=None) -> int:
    """``python -m grun status [--json] [--lang xx]``. Exit 0 when it could read, 2 on bad usage."""
    parser = _Parser(prog="grun status")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--lang", help="language of the text (default: the environment's)")
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 2
    lang = i18n.normalise(args.lang) if args.lang else None
    report = collect()
    print(doctor._json(report) if args.json else render(report, lang))
    return 0
