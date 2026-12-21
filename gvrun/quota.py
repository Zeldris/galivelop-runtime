"""API quotas: how much a key of a provider may still spend (``gvrun.quota/1``, docs/tasks/R13.1.md, DDD D-25,
invariant 19).

- **Limits** (`limits`): the built-in table (`gvrun.quota_table`) with ``<state>/quotas.json`` (``gvrun.quotas/0``,
  `schemas/gvrun.quotas.0.json`, `paths.quotas_path`) on top; an entry of the file replaces the table's entry of that
  name whole. The person writes the file, `gvrun` never does. It is read without blocking nor following a link, only
  if it is a regular file of at most `MAX_LIMITS_BYTES`, UTF-8 JSON without repeated keys nor deeper than
  `MAX_DEPTH`; anything invalid in it (or in the table) is ``quota.bad_limits`` (``path``, ``field``) and no quota is
  granted. Unknown fields are ignored.
- **Windows:** sliding by default (what was spent in the last ``window`` seconds, kept in buckets of 1 s for windows
  up to an hour and of 60 s for longer ones; a bucket partly inside counts whole). Fixed only with ``reset``: a window
  of 86400 s that goes back to zero at ``at`` in the zone ``tz`` (`zoneinfo`; a day with a change of time is 23 or 25
  hours long). A bucket dated more than ``window`` in the future (the clock went back) is dropped.
- **`take`** charges 1 ``requests`` and ``tokens`` tokens to every limit of its unit, all of them or none, holding
  the ``flock`` of the quota only to read, check, add and write. **`block`** makes the quota look exhausted until
  ``now + seconds`` (only lengthens).
- **State:** ``<state>/quota/<name>.lock`` is the ``flock`` (never deleted nor replaced, invariant 5; ``0600``, not
  following a link) and ``<state>/quota/<name>.json`` (`schemas/gvrun.quota.1.json`) the buckets, the counter of the
  fixed windows, ``blocked_until`` and the totals, replaced atomically under the lock. A state that cannot be read or
  is not valid (same hostile-file rules, cap `MAX_STATE_BYTES`) is rewritten from scratch by the next `take` or
  `block` and `status` warns (``quota_state_reset``) while its reset can still matter.

`status` and `limits` are pure reads (D-15): they create nothing. Every function takes `now` (a function or a value,
epoch seconds) so tests can move the clock. Tested on Linux only (SteamOS)."""
from __future__ import annotations

import contextlib
import datetime
import fcntl
import json
import math
import os
import re
import stat
import time
import zoneinfo

from . import fsutil, machine_lock, paths, quota_table, registry
from .errors import GvrunError

STATE_SCHEMA = "gvrun.quota/1"
LIMITS_SCHEMA = "gvrun.quotas/0"
UNITS = ("requests", "tokens")
MAX_LIMITS_BYTES = 64 * 1024
MAX_STATE_BYTES = 1024 * 1024  # a 1 h window in 1 s buckets alone may need thousands of them (more than 64 KiB)
# Worst case of the state a quota's limits can need (`_state_bytes`), as written (compact): a bucket ``[t,n],`` with
# an 11-digit date and a 16-digit count, a record with its key, and the rest of the file. A definition whose worst
# case passes `STATE_BUDGET` is ``quota.bad_limits``: its state could not be read back and the quota would be reset.
BUCKET_BYTES = 32
RECORD_BYTES = 80
STATE_OVERHEAD = 1024
STATE_BUDGET = MAX_STATE_BYTES * 3 // 4  # a margin on top of the worst case
MAX_DEPTH = 16  # the valid files are 6 levels deep at most
MAX_WINDOW = 7 * 86400
FIXED_WINDOW = 86400
MAX_MAX = 10 ** 12
MAX_COUNT = 2 ** 53
MAX_BLOCK = 86400
MAX_TEXT = 1000
MAX_ZONE = 100
STALE_DAYS = 90
POLL_S = 0.25
WaitCancelled = machine_lock.WaitCancelled
_OPEN_FLAGS = os.O_NONBLOCK | getattr(os, "O_NOCTTY", 0) | getattr(os, "O_NOFOLLOW", 0)
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_AT_RE = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
_KEY_RE = re.compile(r"(requests|tokens)/([1-9][0-9]{0,6})")


class _Invalid(Exception):
    """Something in a file read here is not valid; `field` says where."""

    def __init__(self, field: str):
        super().__init__(field)
        self.field = field


# -- reading files written by others ---------------------------------------------------------------------------------

def _no_duplicates(pairs):
    keys = [k for k, _ in pairs]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate key")
    return dict(pairs)


def _too_deep(data) -> bool:
    stack = [(data, 1)]
    while stack:
        value, depth = stack.pop()
        if depth > MAX_DEPTH:
            return True
        if isinstance(value, dict):
            stack.extend((v, depth + 1) for v in value.values())
        elif isinstance(value, list):
            stack.extend((v, depth + 1) for v in value)
    return False


def _read_object(path, cap: int):
    """The JSON object in `path`, or ``None`` when there is no file. Opened without blocking (a FIFO cannot hang it)
    nor following a link; anything else that is not a regular file of at most `cap` bytes holding a UTF-8 JSON object
    without repeated keys nor deeper than `MAX_DEPTH` raises `_Invalid` (``file`` or ``json``). Creates nothing."""
    fd = None
    try:
        try:
            fd = os.open(str(path), os.O_RDONLY | _OPEN_FLAGS)
        except (FileNotFoundError, NotADirectoryError):
            return None
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise _Invalid("file")
        with os.fdopen(fd, "rb") as f:
            fd = None
            raw = f.read(cap + 1)
    except OSError:  # a link (ELOOP), no permission, a read error
        raise _Invalid("file")
    finally:
        if fd is not None:
            os.close(fd)
    if len(raw) > cap:
        raise _Invalid("file")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicates)
    except (ValueError, RecursionError):  # UnicodeDecodeError and too many digits are ValueErrors
        raise _Invalid("json")
    if not isinstance(data, dict) or _too_deep(data):
        raise _Invalid("json")
    return data


def _int(value, low: int, high: int) -> bool:
    """Is `value` an integer (``true`` and ``2.0`` are not) from `low` to `high`?"""
    return isinstance(value, int) and not isinstance(value, bool) and low <= value <= high


def _shown(name) -> str:
    """`name` as it can be shown in a field or message: itself if it is a `registry.safe_name`, else escaped."""
    if registry.safe_name(name):
        return name
    return json.dumps(name if isinstance(name, str) else repr(name), ensure_ascii=True)


# -- limits ----------------------------------------------------------------------------------------------------------

def _zone(name):
    if not isinstance(name, str) or not 0 < len(name) <= MAX_ZONE:
        return None
    try:
        return zoneinfo.ZoneInfo(name)
    except Exception:  # ZoneInfoNotFoundError (a KeyError), ValueError for a path, OSError for a broken file
        return None


def _date(text):
    if not isinstance(text, str) or _DATE_RE.fullmatch(text) is None:
        return None
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        return None


def _text(value) -> bool:
    return (isinstance(value, str) and 0 < len(value.strip()) and len(value) <= MAX_TEXT
            and not any(ord(c) < 0x20 or ord(c) == 0x7F or 0xD800 <= ord(c) <= 0xDFFF for c in value))


def _limit(item, at: str) -> dict:
    if not isinstance(item, dict):
        raise _Invalid(at)
    unit, window, top = item.get("unit"), item.get("window"), item.get("max")
    if not isinstance(unit, str) or unit not in UNITS:
        raise _Invalid(at + ".unit")
    if not _int(window, 1, MAX_WINDOW):
        raise _Invalid(at + ".window")
    if not _int(top, 1, MAX_MAX):
        raise _Invalid(at + ".max")
    reset = item.get("reset")
    if reset is not None:
        if not isinstance(reset, dict):
            raise _Invalid(at + ".reset")
        if not isinstance(reset.get("at"), str) or _AT_RE.fullmatch(reset["at"]) is None:
            raise _Invalid(at + ".reset.at")
        if _zone(reset.get("tz")) is None:
            raise _Invalid(at + ".reset.tz")
        if window != FIXED_WINDOW:
            raise _Invalid(at + ".reset")
        reset = {"at": reset["at"], "tz": reset["tz"]}
    if _date(item.get("checked")) is None:
        raise _Invalid(at + ".checked")
    if not _text(item.get("source")):
        raise _Invalid(at + ".source")
    return {"unit": unit, "window": window, "max": top, "reset": reset, "checked": item["checked"],
            "source": item["source"]}


def _key(limit) -> str:
    """How the state names a limit: its unit and window (two limits of one quota cannot share both)."""
    return "%s/%d" % (limit["unit"], limit["window"])


def _state_bytes(found) -> int:
    """The most bytes the state of a quota with the limits `found` can take: ``window/grain + 1`` buckets for a
    sliding limit (those still, even partly, inside the window), one record for a fixed one."""
    total = STATE_OVERHEAD
    for limit in found:
        total += RECORD_BYTES
        if limit["reset"] is None:
            total += (limit["window"] // _grain(limit["window"]) + 1) * BUCKET_BYTES
    return total


def _validate(data) -> dict:
    """``{name: [limit]}`` from a ``gvrun.quotas/0`` object, or `_Invalid`."""
    if not isinstance(data, dict):
        raise _Invalid("json")
    if data.get("schema") != LIMITS_SCHEMA:
        raise _Invalid("schema")
    quotas = data.get("quotas")
    if not isinstance(quotas, dict):
        raise _Invalid("quotas")
    out = {}
    for name, entry in quotas.items():
        where = "quotas." + _shown(name)
        if not registry.safe_name(name) or not isinstance(entry, dict):
            raise _Invalid(where)
        items = entry.get("limits")
        if not isinstance(items, list):
            raise _Invalid(where + ".limits")
        found, seen = [], set()
        for index, item in enumerate(items):
            at = "%s.limits[%d]" % (where, index)
            limit = _limit(item, at)
            if _key(limit) in seen:
                raise _Invalid(at)
            seen.add(_key(limit))
            found.append(limit)
        if _state_bytes(found) > STATE_BUDGET:  # each quota has its own state file
            raise _Invalid(where + ".limits")
        out[name] = found
    return out


def limits() -> dict:
    """``{name: [limit]}``: the built-in table with ``quotas.json`` on top (an entry of the file replaces the table's
    whole). Each limit is ``{"unit", "window", "max", "reset", "checked", "source"}``. No file means the table alone;
    anything invalid in either raises ``quota.bad_limits`` (``path``, ``field``). Creates nothing."""
    try:
        out = _validate(quota_table.TABLE)
    except _Invalid as exc:
        raise GvrunError("quota.bad_limits", path=str(quota_table.__file__), field=exc.field)
    path = paths.quotas_path()
    try:
        data = _read_object(path, MAX_LIMITS_BYTES)
        mine = {} if data is None else _validate(data)
    except _Invalid as exc:
        raise GvrunError("quota.bad_limits", path=str(path), field=exc.field)
    out.update(mine)
    return out


def _limits_of(name) -> list:
    if not registry.safe_name(name):
        raise GvrunError("quota.bad_name", name=_shown(name))
    known = limits()
    if name not in known:
        raise GvrunError("quota.unknown", name=name)
    return known[name]


# -- windows ---------------------------------------------------------------------------------------------------------

def _clock(now):
    if now is None:
        return time.time
    if callable(now):
        return now
    return lambda: now


def _grain(window: int) -> int:
    return 1 if window <= 3600 else 60


def _period(reset, now) -> tuple:
    """``(start, end)``, epoch seconds, of the fixed window that holds `now`: from the last ``at`` in ``tz`` at or
    before `now` to the next one (a day with a change of time is 23 or 25 hours long)."""
    zone = zoneinfo.ZoneInfo(reset["tz"])
    hour, minute = (int(x) for x in reset["at"].split(":"))

    def instant(day):
        return datetime.datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone).timestamp()

    day = datetime.datetime.fromtimestamp(now, zone).date()
    while instant(day) > now:
        day -= datetime.timedelta(days=1)
    nxt = day + datetime.timedelta(days=1)
    while instant(nxt) <= now:  # only around a gap of the zone at that hour
        day, nxt = nxt, nxt + datetime.timedelta(days=1)
    return math.floor(instant(day)), math.ceil(instant(nxt))


def _current(limit, record, now) -> tuple:
    """``(record, end)``: what the state keeps for `limit`, cleaned at `now`. Sliding: ``{"buckets": [[t, n]]}`` with
    the buckets still (even partly) inside the window and none dated more than ``window`` in the future, and `end`
    ``None``. Fixed: ``{"start", "used"}`` of the current window, and `end` when it goes back to zero. A record of the
    other kind (the limit changed) counts as empty."""
    window = limit["window"]
    record = record or {}
    if limit["reset"] is None:
        grain = _grain(window)
        merged = {}
        for t, n in record.get("buckets") or []:
            if t + grain > now - window and t <= now + window:
                merged[t] = merged.get(t, 0) + n
        return {"buckets": [[t, merged[t]] for t in sorted(merged) if merged[t] > 0]}, None
    start, end = _period(limit["reset"], now)
    used = 0
    stored = record.get("start")
    if stored is not None and start < stored <= now + window:
        # The clock went back: the window already started stays (with what was used in it) until the clock passes it,
        # or going forward again would find it empty and grant `max` again.
        return {"start": stored, "used": record["used"]}, _period(limit["reset"], stored)[1]
    if stored == start:
        used = record["used"]
    return {"start": start, "used": used}, end


def _used(record) -> int:
    if "buckets" in record:
        return sum(n for _, n in record["buckets"])
    return record["used"]


def _retry(limit, record, end, excess: int, now) -> int:
    """Whole seconds from `now` until `excess` more fits in `limit`: until enough buckets leave the window, or the
    next reset."""
    if end is not None:
        return max(1, math.ceil(end - now))
    grain, gone = _grain(limit["window"]), 0
    for t, n in record["buckets"]:
        gone += n
        if gone >= excess:
            return max(1, math.ceil(t + grain + limit["window"] - now))
    return max(1, math.ceil(limit["window"]))  # not reached: the cost never exceeds `max`


def _charge(limit, record, amount: int, now) -> None:
    if "buckets" not in record:
        record["used"] += amount
        return
    grain = _grain(limit["window"])
    t = int(now // grain) * grain
    for bucket in record["buckets"]:
        if bucket[0] == t:
            bucket[1] += amount
            return
    record["buckets"].append([t, amount])
    record["buckets"].sort()


# -- state -----------------------------------------------------------------------------------------------------------

def _empty(name: str) -> dict:
    return {"schema": STATE_SCHEMA, "name": name, "limits": {}, "blocked_until": None,
            "spent": {"requests": 0, "tokens": 0}, "reset_at": None}


def _valid_record(value) -> dict:
    if not isinstance(value, dict):
        raise _Invalid("limits")
    if "buckets" in value:
        buckets = value["buckets"]
        if not isinstance(buckets, list):
            raise _Invalid("limits")
        for bucket in buckets:
            if (not isinstance(bucket, list) or len(bucket) != 2
                    or not _int(bucket[0], 0, MAX_COUNT) or not _int(bucket[1], 0, MAX_COUNT)):
                raise _Invalid("limits")
        return {"buckets": [list(b) for b in buckets]}
    if not _int(value.get("start"), 0, MAX_COUNT) or not _int(value.get("used"), 0, MAX_COUNT):
        raise _Invalid("limits")
    return {"start": value["start"], "used": value["used"]}


def _valid_state(data, name: str) -> dict:
    if data.get("schema") != STATE_SCHEMA or data.get("name") != name:
        raise _Invalid("schema")
    records = data.get("limits")
    if not isinstance(records, dict):
        raise _Invalid("limits")
    out = _empty(name)
    for key, value in records.items():
        if _KEY_RE.fullmatch(key) is None:
            raise _Invalid("limits")
        out["limits"][key] = _valid_record(value)
    blocked = data.get("blocked_until")
    if blocked is not None and not _int(blocked, 0, MAX_COUNT):
        raise _Invalid("blocked_until")
    spent = data.get("spent")
    if not isinstance(spent, dict) or not all(_int(spent.get(u), 0, MAX_COUNT) for u in UNITS):
        raise _Invalid("spent")
    reset_at = data.get("reset_at")
    if reset_at is not None and not _int(reset_at, 0, MAX_COUNT):
        raise _Invalid("reset_at")
    out.update(blocked_until=blocked, spent={u: spent[u] for u in UNITS}, reset_at=reset_at)
    return out


def _read_state(name: str) -> tuple:
    """``(state, corrupt)``: the state of quota `name`, or an empty one when there is none (``corrupt`` false) or it
    cannot be read or is not valid (``corrupt`` true). Creates nothing."""
    try:
        data = _read_object(paths.quota_state_path(name), MAX_STATE_BYTES)
        if data is None:
            return _empty(name), False
        return _valid_state(data, name), False
    except _Invalid:
        return _empty(name), True


def _now_text() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_state(name: str, state: dict, records: dict) -> None:
    """Replace the state file (under the lock) with `state` and the cleaned `records` of the current limits."""
    data = {"schema": STATE_SCHEMA, "name": name, "limits": records, "blocked_until": state["blocked_until"],
            "spent": state["spent"], "reset_at": state["reset_at"], "updated": _now_text()}
    path = paths.quota_state_path(name)
    # Compact: indented, a week of 60 s buckets in two limits passes `MAX_STATE_BYTES` and would read back as corrupt.
    text = json.dumps(data, separators=(",", ":"), sort_keys=True, ensure_ascii=False) + "\n"
    size = len(text.encode("utf-8"))
    if size > MAX_STATE_BYTES:  # `_validate` keeps it below; never write what `_read_state` would throw away
        raise GvrunError("quota.unavailable", path=str(path),
                        reason="state of %d bytes, more than %d" % (size, MAX_STATE_BYTES))
    try:
        fsutil.write_text(path, text, mode=0o600)
    except OSError as exc:
        raise GvrunError("quota.unavailable", path=str(path), reason=exc.strerror or str(exc))


@contextlib.contextmanager
def _locked(name: str):
    """The ``flock`` of quota `name` for the ``with`` block. The file is created ``0600`` when missing and never
    deleted nor replaced; a link or anything that is not a regular file is ``quota.unavailable``."""
    path = paths.quota_lock_path(name)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_RDWR | os.O_CREAT | _OPEN_FLAGS, 0o600)
    except OSError as exc:
        raise GvrunError("quota.unavailable", path=str(path), reason=exc.strerror or str(exc))
    try:
        try:
            regular = stat.S_ISREG(os.fstat(fd).st_mode)
            if regular:
                fcntl.flock(fd, fcntl.LOCK_EX)
        except OSError as exc:
            raise GvrunError("quota.unavailable", path=str(path), reason=exc.strerror or str(exc))
        if not regular:
            raise GvrunError("quota.unavailable", path=str(path), reason="not a regular file")
        yield
    finally:
        os.close(fd)  # closing releases the lock


# -- taking ----------------------------------------------------------------------------------------------------------

def _bad_argument(argument: str, value):
    return GvrunError("quota.bad_argument", argument=argument, value=repr(value))


def _limit_text(limit) -> str:
    when = "%d s" % limit["window"] if limit["reset"] is None else "%s %s" % (limit["reset"]["at"], limit["reset"]["tz"])
    return "%d %s / %s" % (limit["max"], limit["unit"], when)


def _attempt(name: str, found: list, cost: dict, now) -> tuple:
    """One try under the lock: ``(None, None, None)`` when granted (and charged), else ``(retry_after, reason,
    limit)`` of whatever makes the wait longest, with nothing charged."""
    with _locked(name):
        state, corrupt = _read_state(name)
        records, worst = {}, None
        for limit in found:
            record, end = _current(limit, state["limits"].get(_key(limit)), now)
            records[_key(limit)] = record
            excess = _used(record) + cost[limit["unit"]] - limit["max"]
            if excess > 0:
                wait = _retry(limit, record, end, excess, now)
                if worst is None or wait > worst[0]:
                    worst = (wait, "limit", limit)
        blocked = state["blocked_until"]
        if blocked is not None and blocked > now:
            wait = math.ceil(blocked - now)
            if worst is None or wait > worst[0]:
                worst = (wait, "block", None)
        if worst is not None:
            return worst
        for limit in found:
            _charge(limit, records[_key(limit)], cost[limit["unit"]], now)
        state["spent"] = {u: min(MAX_COUNT, state["spent"][u] + cost[u]) for u in UNITS}
        if corrupt:
            state["reset_at"] = int(now)
        _write_state(name, state, records)
    return None, None, None


def _write_wait(name: str, app):
    """The wait record (``gvrun.wait/0``, resource ``quota:<name>``) of this process; its path, or ``None``."""
    pid = os.getpid()
    path = registry.waiting_dir() / ("%d-quota:%s.json" % (pid, name))
    record = {"schema": registry.WAIT_SCHEMA, "app": app, "pid": pid, "pidStart": registry.pid_start(pid),
              "resource": "quota:" + name, "entry": None, "since": _now_text()}
    try:
        fsutil.write_json(path, record, mode=0o600)
    except Exception:
        return None
    return path


def _nap(seconds, clock, sleep, should_cancel) -> None:
    end = clock() + seconds
    while True:
        if should_cancel is not None and should_cancel():
            raise WaitCancelled()
        left = end - clock()
        if left <= 0:
            return
        sleep(min(left, POLL_S))


def take(name, tokens=0, wait=0, should_cancel=None, app=None, now=None, sleep=None) -> dict:
    """Spend 1 request and `tokens` tokens of quota `name`: ``{"granted": True, "name", "spent": {"requests",
    "tokens"}}``. Every limit of the quota is charged, or none.

    When it does not fit (or a `block` is on) it raises ``quota.exhausted`` with ``retry_after`` (whole seconds until
    it fits, the longest of all) and ``reason`` (``limit``, with ``limit``, ``unit``, ``window`` and ``max``, or
    ``block``), unless `wait` (seconds) leaves room for ``retry_after``: then it writes a wait record (resource
    ``quota:<name>``), sleeps (`should_cancel` true raises `WaitCancelled`) and tries again; the record is removed at
    the end. Before charging anything: ``quota.bad_name``, ``quota.bad_limits``, ``quota.unknown``,
    ``quota.too_big`` (a limit whose ``max`` is below the cost, always) and ``quota.bad_argument``. `now` (a function
    or a value, the latter only with no `wait`) and `sleep` replace the clock for tests."""
    if not _int(tokens, 0, MAX_MAX):
        raise _bad_argument("tokens", tokens)
    if (isinstance(wait, bool) or not isinstance(wait, (int, float)) or not math.isfinite(wait)
            or not 0 <= wait <= MAX_COUNT):
        raise _bad_argument("wait", wait)
    if wait > 0 and now is not None and not callable(now):  # a clock that never moves: the wait would never end
        raise _bad_argument("now", now)
    if app is not None and not isinstance(app, str):
        raise _bad_argument("app", app)
    clock = _clock(now)
    sleep = time.sleep if sleep is None else sleep
    cost = {"requests": 1, "tokens": tokens}
    deadline = clock() + wait
    waiting = None
    try:
        while True:
            found = _limits_of(name)  # again on every try: the person may change the limits while it waits
            for limit in found:
                if limit["max"] < cost[limit["unit"]]:
                    raise GvrunError("quota.too_big", name=name, unit=limit["unit"], max=limit["max"],
                                    cost=cost[limit["unit"]])
            retry, reason, limit = _attempt(name, found, cost, clock())
            if retry is None:
                return {"granted": True, "name": name, "spent": dict(cost)}
            if retry > deadline - clock():
                raise GvrunError("quota.exhausted", name=name, retry_after=retry, reason=reason,
                                limit="-" if limit is None else _limit_text(limit),
                                unit=None if limit is None else limit["unit"],
                                window=None if limit is None else limit["window"],
                                max=None if limit is None else limit["max"])
            if waiting is None:
                waiting = _write_wait(name, app)
            _nap(retry, clock, sleep, should_cancel)
    finally:
        registry.remove_wait(waiting)


def block(name, seconds, now=None) -> dict:
    """Make quota `name` look exhausted for everyone until ``now + seconds`` (an integer from 1 to `MAX_BLOCK`; what
    an application does on a 429). Only lengthens: a block that ends later stays. ``{"name", "blocked_until"}``
    (epoch seconds). Raises ``quota.bad_argument``, ``quota.bad_name``, ``quota.bad_limits``, ``quota.unknown``."""
    if not _int(seconds, 1, MAX_BLOCK):
        raise _bad_argument("seconds", seconds)
    found = _limits_of(name)
    t = _clock(now)()
    until = math.ceil(t + seconds)
    with _locked(name):
        state, corrupt = _read_state(name)
        if not corrupt and state["blocked_until"] is not None and state["blocked_until"] >= until:
            return {"name": name, "blocked_until": state["blocked_until"]}
        state["blocked_until"] = until
        if corrupt:
            state["reset_at"] = int(t)
        records = {_key(limit): _current(limit, state["limits"].get(_key(limit)), t)[0] for limit in found}
        _write_state(name, state, records)
    return {"name": name, "blocked_until": until}


# -- reading ---------------------------------------------------------------------------------------------------------

def _stale(checked: str, now) -> bool:
    today = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).date()
    return (today - datetime.date.fromisoformat(checked)).days > STALE_DAYS


def status(name=None, now=None) -> dict:
    """``{"quotas": {name: {"limits", "blocked_until", "spent", "state_reset"}}, "warnings": [{"code", "params"}]}``
    for every known quota, or only `name`. Each limit is the one of `limits` plus ``used`` (in its window now) and
    ``stale`` (``checked`` more than `STALE_DAYS` days ago); ``blocked_until`` is ``None`` unless a block is on;
    ``spent`` the totals since the state was created. ``state_reset`` (and a ``quota_state_reset`` warning) when the
    state cannot be read or is not valid, or was rewritten from scratch less than its longest window ago. Raises
    ``quota.bad_name``, ``quota.bad_limits``, ``quota.unknown``. A pure read: creates nothing."""
    t = _clock(now)()
    if name is None:
        known = limits()
        names = sorted(known)
    else:
        found = _limits_of(name)
        known, names = {name: found}, [name]
    quotas, warnings = {}, []
    for each in names:
        state, corrupt = _read_state(each)
        rows = []
        for limit in known[each]:
            record, _ = _current(limit, state["limits"].get(_key(limit)), t)
            rows.append(dict(limit, used=_used(record), stale=_stale(limit["checked"], t)))
        longest = max([FIXED_WINDOW] + [limit["window"] for limit in known[each]])
        reset = corrupt or (state["reset_at"] is not None and state["reset_at"] + longest > t)
        blocked = state["blocked_until"]
        quotas[each] = {"limits": rows, "blocked_until": blocked if blocked is not None and blocked > t else None,
                        "spent": dict(state["spent"]), "state_reset": reset}
        if reset:
            warnings.append({"code": "quota_state_reset",
                             "params": {"name": each, "path": str(paths.quota_state_path(each))}})
    return {"quotas": quotas, "warnings": warnings}
