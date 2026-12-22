"""API quotas (R13.1, D-25, invariant 19): limits from the table and quotas.json, sliding and fixed windows, take,
block, wait, the state file, and one test per hostile record of quotas.json and of the state."""
import datetime
import errno
import fcntl
import json
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from gvrun import paths, quota, quota_table, registry
from gvrun.errors import GvrunError
from tests import jsonschema_lite as js

ROOT = Path(__file__).resolve().parent.parent
STATE_SCHEMA = json.loads((ROOT / "schemas" / "gvrun.quota.1.json").read_text(encoding="utf-8"))
LIMITS_SCHEMA = json.loads((ROOT / "schemas" / "gvrun.quotas.0.json").read_text(encoding="utf-8"))
UTC = datetime.timezone.utc
T0 = int(datetime.datetime(2026, 12, 20, 12, 0, tzinfo=UTC).timestamp())  # a multiple of 60


def utc(*args) -> int:
    return int(datetime.datetime(*args, tzinfo=UTC).timestamp())


def lim(unit="requests", window=60, top=3, reset=None, checked="9999-01-01", source="test"):
    """A limit for a test. The default `checked` is never stale, whatever the date the tests run."""
    out = {"unit": unit, "window": window, "max": top, "checked": checked, "source": source}
    if reset is not None:
        out["reset"] = reset
    return out


class Clock:
    """A clock for `now` and `sleep`: sleeping moves it."""

    def __init__(self, t):
        self.t = t
        self.slept = []
        self.during = None  # called on every sleep (to look at the files while it waits)

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        if self.during is not None:
            self.during()
        self.slept.append(seconds)
        self.t += seconds


SHIPPED_TABLE = quota_table.TABLE


def without_shipped_table(test):
    """Empty the built-in table for `test`: its `checked` dates turn stale with time, and `doctor` then warns. It only
    reaches this process, not the ones the test starts."""
    empty = mock.patch("gvrun.quota_table.TABLE", {"schema": "gvrun.quotas/0", "quotas": {}})
    empty.start()
    test.addCleanup(empty.stop)


class QuotaBase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.state = self.tmp / "state"
        env = mock.patch.dict(os.environ, {"GALIVELOP_STATE_HOME": str(self.state)})
        env.start()
        self.addCleanup(env.stop)
        without_shipped_table(self)

    def quotas(self, entries=None, raw=None):
        self.state.mkdir(parents=True, exist_ok=True)
        if raw is None:
            raw = json.dumps({"schema": "gvrun.quotas/0",
                              "quotas": {name: {"limits": items} for name, items in (entries or {}).items()}})
        (self.state / "quotas.json").write_bytes(raw if isinstance(raw, bytes) else raw.encode("utf-8"))

    def assert_code(self, cm, code, field=None):
        self.assertEqual(cm.exception.code, code, cm.exception.params)
        if field is not None:
            self.assertEqual(cm.exception.params.get("field"), field)

    def exhausted(self, name="a", **kw):
        with self.assertRaises(GvrunError) as cm:
            quota.take(name, **kw)
        self.assert_code(cm, "quota.exhausted")
        return cm.exception.params

    def state_of(self, name="a"):
        return json.loads(paths.quota_state_path(name).read_text(encoding="utf-8"))

    def used(self, name="a", now=T0):
        return [row["used"] for row in quota.status(name, now=now)["quotas"][name]["limits"]]


class SlidingTests(QuotaBase):
    def test_buckets_leave_the_window(self):
        self.quotas({"a": [lim(window=60, top=3)]})
        for dt in (0, 10, 20):
            self.assertTrue(quota.take("a", now=T0 + dt)["granted"])
        params = self.exhausted(now=T0 + 30)
        self.assertEqual((params["retry_after"], params["reason"]), (31, "limit"))  # bucket T0 leaves at T0+61
        self.assertEqual((params["unit"], params["window"], params["max"]), ("requests", 60, 3))
        self.assertEqual(self.exhausted(now=T0 + 60.5)["retry_after"], 1)  # partly inside: counts whole
        self.assertTrue(quota.take("a", now=T0 + 61)["granted"])
        self.exhausted(now=T0 + 62)

    def test_retry_after_counts_as_many_buckets_as_needed(self):
        self.quotas({"a": [lim(unit="tokens", window=60, top=100)]})
        quota.take("a", tokens=30, now=T0)
        quota.take("a", tokens=30, now=T0 + 10)
        quota.take("a", tokens=30, now=T0 + 20)
        self.assertEqual(self.exhausted(tokens=50, now=T0 + 30)["retry_after"], 41)  # T0 and T0+10 must leave

    def test_long_windows_use_60_s_buckets(self):
        self.quotas({"a": [lim(window=7200, top=2)]})
        quota.take("a", now=T0 + 5)
        quota.take("a", now=T0 + 50)
        self.assertEqual(self.state_of()["limits"]["requests/7200"], {"buckets": [[T0, 2]]})
        self.assertEqual(self.exhausted(now=T0 + 100)["retry_after"], 60 + 7200 - 100)
        self.assertTrue(quota.take("a", now=T0 + 7260)["granted"])

    def test_old_buckets_are_dropped_from_the_file(self):
        self.quotas({"a": [lim(window=60, top=3)]})
        quota.take("a", now=T0)
        quota.take("a", now=T0 + 100)
        self.assertEqual(self.state_of()["limits"]["requests/60"], {"buckets": [[T0 + 100, 1]]})

    def test_a_bucket_more_than_a_window_in_the_future_is_dropped(self):
        self.quotas({"a": [lim(window=60, top=3)]})
        self.write_state({"requests/60": {"buckets": [[T0 + 61, 3]]}})
        self.assertTrue(quota.take("a", now=T0)["granted"])
        self.assertEqual(self.state_of()["limits"]["requests/60"], {"buckets": [[T0, 1]]})

    def test_a_bucket_in_the_future_inside_a_window_still_counts(self):
        self.quotas({"a": [lim(window=60, top=3)]})
        self.write_state({"requests/60": {"buckets": [[T0 + 30, 3]]}})
        self.assertEqual(self.exhausted(now=T0)["retry_after"], 91)

    def write_state(self, records, **extra):
        data = {"schema": "gvrun.quota/1", "name": "a", "limits": records, "blocked_until": None,
                "spent": {"requests": 0, "tokens": 0}, "reset_at": None}
        data.update(extra)
        path = paths.quota_state_path("a")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")


class FixedTests(QuotaBase):
    def test_goes_back_to_zero_at_the_hour(self):
        self.quotas({"a": [lim(window=86400, top=2, reset={"at": "00:00", "tz": "UTC"})]})
        now = utc(2026, 12, 20, 23, 0)
        quota.take("a", now=now)
        quota.take("a", now=now + 10)
        params = self.exhausted(now=now + 1800)
        self.assertEqual((params["retry_after"], params["reason"]), (1800, "limit"))
        self.exhausted(now=utc(2026, 12, 20, 23, 59, 59))
        self.assertTrue(quota.take("a", now=utc(2026, 12, 21, 0, 0))["granted"])
        self.assertEqual(self.state_of()["limits"]["requests/86400"], {"start": utc(2026, 12, 21), "used": 1})

    def test_reset_at_another_hour(self):
        self.quotas({"a": [lim(window=86400, top=1, reset={"at": "07:30", "tz": "UTC"})]})
        quota.take("a", now=utc(2026, 12, 20, 7, 29))  # the window of the day before
        self.assertEqual(self.exhausted(now=utc(2026, 12, 20, 7, 0))["retry_after"], 1800)
        self.assertTrue(quota.take("a", now=utc(2026, 12, 20, 7, 30))["granted"])
        self.assertEqual(self.exhausted(now=utc(2026, 12, 20, 8, 0))["retry_after"], 86400 - 1800)

    def test_a_day_with_a_change_of_time_in_madrid(self):
        self.quotas({"a": [lim(window=86400, top=1, reset={"at": "00:00", "tz": "Europe/Madrid"})]})
        # 2026-03-29: 02:00 CET becomes 03:00 CEST, a day of 23 hours. Noon CEST is 10:00 UTC; the next midnight
        # (CEST) is 22:00 UTC: 12 hours, not the 13 a day of 24 hours would give.
        quota.take("a", now=utc(2026, 3, 29, 10, 0))
        self.assertEqual(self.exhausted(now=utc(2026, 3, 29, 10, 0))["retry_after"], 12 * 3600)
        self.assertEqual(self.state_of()["limits"]["requests/86400"]["start"], utc(2026, 3, 28, 23, 0))
        self.exhausted(now=utc(2026, 3, 29, 21, 59, 59))
        self.assertTrue(quota.take("a", now=utc(2026, 3, 29, 22, 0))["granted"])
        # 2026-10-25: 03:00 CEST becomes 02:00 CET, a day of 25 hours, from 22:00 UTC of the 24th to 23:00 UTC.
        quota.take("a", now=utc(2026, 10, 25, 11, 0))
        self.assertEqual(self.exhausted(now=utc(2026, 10, 25, 11, 0))["retry_after"], 12 * 3600)
        self.assertEqual(self.state_of()["limits"]["requests/86400"]["start"], utc(2026, 10, 24, 22, 0))
        self.exhausted(now=utc(2026, 10, 25, 22, 59, 59))
        self.assertTrue(quota.take("a", now=utc(2026, 10, 25, 23, 0))["granted"])

    def test_a_clock_that_goes_back_does_not_reopen_the_day(self):
        # 3 a day from 00:00 UTC: 2 on day D, 1 with the clock a day behind, then D again: no more than 3 on D.
        self.quotas({"a": [lim(window=86400, top=3, reset={"at": "00:00", "tz": "UTC"})]})
        day = utc(2026, 12, 20)
        quota.take("a", now=day + 10 * 3600)
        quota.take("a", now=day + 10 * 3600 + 60)
        behind = day - 86400 + 10 * 3600
        self.assertTrue(quota.take("a", now=behind)["granted"])  # the 3rd of the window of D, already started
        self.assertEqual(self.state_of()["limits"]["requests/86400"], {"start": day, "used": 3})
        params = self.exhausted(now=behind)
        self.assertEqual((params["reason"], params["retry_after"]), ("limit", day + 86400 - behind))
        self.assertEqual(self.used(now=behind), [3])
        params = self.exhausted(now=day + 11 * 3600)
        self.assertEqual((params["reason"], params["retry_after"]), ("limit", 13 * 3600))
        self.assertEqual(self.used(now=day + 11 * 3600), [3])
        self.assertTrue(quota.take("a", now=day + 86400)["granted"])  # D+1 starts from zero


class TakeTests(QuotaBase):
    def test_tokens_are_charged_and_recorded_without_a_tokens_limit(self):
        self.quotas({"a": [lim(unit="tokens", window=60, top=1000)], "b": [lim(top=10)]})
        quota.take("a", tokens=600, now=T0)
        params = self.exhausted(tokens=500, now=T0)
        self.assertEqual(params["unit"], "tokens")
        quota.take("a", tokens=400, now=T0)
        self.assertEqual(self.used("a"), [1000])
        self.assertEqual(quota.status("a", now=T0)["quotas"]["a"]["spent"], {"requests": 2, "tokens": 1000})
        quota.take("b", tokens=77, now=T0)
        self.assertEqual(quota.status("b", now=T0)["quotas"]["b"]["spent"], {"requests": 1, "tokens": 77})

    def test_all_limits_or_none(self):
        self.quotas({"a": [lim(window=60, top=5), lim(unit="tokens", window=60, top=100)]})
        quota.take("a", tokens=80, now=T0)
        self.exhausted(tokens=30, now=T0)
        self.assertEqual(self.used(), [1, 80])  # the requests limit was not charged either
        self.assertEqual(self.state_of()["spent"], {"requests": 1, "tokens": 80})

    def test_retry_after_is_the_longest_of_all(self):
        self.quotas({"a": [lim(window=60, top=1), lim(unit="tokens", window=3600, top=10)]})
        quota.take("a", tokens=10, now=T0)
        params = self.exhausted(tokens=1, now=T0 + 5)
        self.assertEqual((params["retry_after"], params["unit"]), (3596, "tokens"))

    def test_too_big_is_always_an_error_and_charges_nothing(self):
        self.quotas({"a": [lim(window=60, top=3), lim(unit="tokens", window=60, top=100)]})
        with self.assertRaises(GvrunError) as cm:
            quota.take("a", tokens=101, wait=1000, now=Clock(T0))
        self.assert_code(cm, "quota.too_big")
        self.assertEqual((cm.exception.params["unit"], cm.exception.params["max"], cm.exception.params["cost"]),
                         ("tokens", 100, 101))
        self.assertFalse(paths.quota_state_path("a").exists())

    def test_unknown_quota(self):
        for setup in (lambda: None, lambda: self.quotas({"b": [lim()]})):
            setup()
            for call in (lambda: quota.take("a"), lambda: quota.block("a", 10), lambda: quota.status("a")):
                with self.assertRaises(GvrunError) as cm:
                    call()
                self.assert_code(cm, "quota.unknown")
        self.assertFalse(paths.quota_dir().exists())

    def test_bad_name(self):
        self.quotas({"a": [lim()]})
        for name in ("", "../a", ".a", "a b", "a/b", "x" * 101, None, 3, "quota:a"):
            calls = [lambda: quota.take(name), lambda: quota.block(name, 10)]
            if name is not None:  # status(None) is every quota
                calls.append(lambda: quota.status(name))
            for call in calls:
                with self.assertRaises(GvrunError) as cm:
                    call()
                self.assert_code(cm, "quota.bad_name")
        self.assertFalse(paths.quota_dir().exists())

    def test_bad_arguments(self):
        self.quotas({"a": [lim()]})
        for kw, argument in (({"tokens": -1}, "tokens"), ({"tokens": True}, "tokens"), ({"tokens": 2.0}, "tokens"),
                             ({"wait": -1}, "wait"), ({"wait": float("nan")}, "wait"), ({"wait": "1"}, "wait"),
                             ({"app": 3}, "app")):
            with self.assertRaises(GvrunError) as cm:
                quota.take("a", **kw)
            self.assert_code(cm, "quota.bad_argument")
            self.assertEqual(cm.exception.params["argument"], argument)
        self.assertFalse(paths.quota_dir().exists())

    def test_the_lock_file_is_0600_and_never_replaced(self):
        self.quotas({"a": [lim(top=10)]})
        quota.take("a", now=T0)
        info = os.stat(paths.quota_lock_path("a"))
        self.assertEqual(stat.S_IMODE(info.st_mode), 0o600)
        quota.take("a", now=T0)
        quota.block("a", 5, now=T0)
        self.assertEqual(os.stat(paths.quota_lock_path("a")).st_ino, info.st_ino)
        self.assertEqual(stat.S_IMODE(os.stat(paths.quota_state_path("a")).st_mode), 0o600)

    def test_a_linked_lock_file_is_not_followed(self):
        self.quotas({"a": [lim()]})
        target = self.tmp / "elsewhere"
        target.write_text("keep", encoding="utf-8")
        paths.quota_dir().mkdir(parents=True)
        os.symlink(str(target), str(paths.quota_lock_path("a")))
        with self.assertRaises(GvrunError) as cm:
            quota.take("a", now=T0)
        self.assert_code(cm, "quota.unavailable")
        self.assertEqual(target.read_text(encoding="utf-8"), "keep")
        self.assertFalse(paths.quota_state_path("a").exists())

    def test_a_lock_file_that_is_a_fifo_is_refused(self):
        self.quotas({"a": [lim()]})
        paths.quota_dir().mkdir(parents=True)
        os.mkfifo(str(paths.quota_lock_path("a")))
        with self.assertRaises(GvrunError) as cm:
            quota.take("a", now=T0)
        self.assert_code(cm, "quota.unavailable")

    def test_the_state_follows_its_schema(self):
        self.quotas({"a": [lim(top=10), lim(unit="tokens", window=86400, top=100,
                                            reset={"at": "00:00", "tz": "UTC"})]})
        quota.take("a", tokens=5, now=T0)
        quota.block("a", 30, now=T0)
        data = self.state_of()
        self.assertEqual(js.errors(data, STATE_SCHEMA, STATE_SCHEMA), [])
        for record in data["limits"].values():
            self.assertEqual(js.errors(record, {"$ref": "#/$defs/record"}, STATE_SCHEMA), [])
        self.assertNotEqual(js.errors({"schema": "gvrun.quota/0"}, STATE_SCHEMA, STATE_SCHEMA), [])

    def test_a_quotas_file_follows_its_schema(self):
        data = {"schema": "gvrun.quotas/0", "quotas": {"a": {"limits": [
            lim(), lim(unit="tokens", window=86400, top=9, reset={"at": "00:00", "tz": "UTC"})]}}}
        self.assertEqual(js.errors(data, LIMITS_SCHEMA, LIMITS_SCHEMA), [])
        self.assertEqual(js.errors(data["quotas"]["a"], {"$ref": "#/$defs/quota"}, LIMITS_SCHEMA), [])
        self.assertNotEqual(js.errors(lim(unit="bytes"), {"$ref": "#/$defs/limit"}, LIMITS_SCHEMA), [])


class SchemaRejectsTests(unittest.TestCase):
    """The schemas reject what gvrun rejects (those of the files; see their `description` for what they cannot say)."""

    def quotas_errors(self, limit=None, name="a", data=None):
        if data is None:
            data = {"schema": "gvrun.quotas/0", "quotas": {name: {"limits": [limit or lim()]}}}
        return js.errors(data, LIMITS_SCHEMA, LIMITS_SCHEMA)

    def test_valid_limits_pass(self):
        for limit in (lim(), lim(window=604800, top=10 ** 12, source="x" * 1000), dict(lim(), reset=None),
                      lim(window=86400, reset={"at": "23:59", "tz": "Europe/Madrid"})):
            self.assertEqual(self.quotas_errors(limit), [], limit)
        self.assertEqual(self.quotas_errors(data=SHIPPED_TABLE), [])

    def test_invalid_limits_fail(self):
        cases = [("unit", lim(unit="bytes")), ("window", lim(window=0)), ("window", lim(window=604801)),
                 ("max", lim(top=10 ** 12 + 1)), ("source", lim(source="x" * 1001)), ("source", lim(source="  ")),
                 ("source", lim(source="a\nb")), ("source", lim(source="a\n")), ("checked", lim(checked="2026-1-1")),
                 ("reset", lim(window=86400, reset={"at": "00:00", "tz": ""})),
                 ("anyOf", lim(window=60, reset={"at": "00:00", "tz": "UTC"}))]
        for where, limit in cases:
            found = self.quotas_errors(limit)
            self.assertTrue(any(where in e for e in found), (where, limit, found))
        for name in ("a b", ".a", "a\n", "x" * 101):
            found = self.quotas_errors(name=name)
            self.assertTrue(any(" key " in e for e in found), (name, found))
        found = self.quotas_errors(data={"schema": "gvrun.quotas/0", "quotas": {"a": {"limits": 3}}})
        self.assertTrue(any("$.quotas.a.limits" in e for e in found), found)

    def state_errors(self, **changes):
        data = dict(quota._empty("a"), **changes)
        return js.errors(data, STATE_SCHEMA, STATE_SCHEMA)

    def test_the_state_schema_agrees_with_gvrun_on_the_records(self):
        top = quota.MAX_COUNT
        good = [{"buckets": []}, {"buckets": [[0, top]]}, {"start": 0, "used": top},
                {"buckets": [], "start": "x"}]
        bad = [{}, {"buckets": [[1]]}, {"buckets": [[1, 2, 3]]}, {"buckets": [[1, top + 1]]}, {"buckets": 3},
               {"buckets": 3, "start": 0, "used": 0}, {"start": 0}, {"start": 0, "used": top + 1}, 3]
        for record, valid in [(r, True) for r in good] + [(r, False) for r in bad]:
            data = dict(quota._empty("a"), limits={"requests/60": record})
            self.assertEqual(self.state_errors(limits=data["limits"]) == [], valid, record)
            try:
                quota._valid_state(data, "a")
                accepted = True
            except quota._Invalid:
                accepted = False
            self.assertEqual(accepted, valid, record)

    def test_invalid_keys_and_totals_of_the_state_fail(self):
        for key in ("bytes/60", "requests/0", "requests/60\n"):
            found = self.state_errors(limits={key: {"buckets": []}})
            self.assertTrue(any(" key " in e for e in found), (key, found))
        over = quota.MAX_COUNT + 1
        for changes in ({"blocked_until": over}, {"reset_at": over}, {"spent": {"requests": over, "tokens": 0}},
                        {"spent": {"requests": 0, "tokens": over}}):
            found = self.state_errors(**changes)
            self.assertTrue(any("is above" in e for e in found), (changes, found))

    def test_the_numbers_of_the_schema_and_the_protocol_are_those_of_the_code(self):
        limit = LIMITS_SCHEMA["$defs"]["limit"]
        props = limit["properties"]
        self.assertEqual((props["window"]["maximum"], props["max"]["maximum"]), (quota.MAX_WINDOW, quota.MAX_MAX))
        self.assertEqual(props["source"]["maxLength"], quota.MAX_TEXT)
        self.assertEqual(props["reset"]["oneOf"][1]["properties"]["tz"]["maxLength"], quota.MAX_ZONE)
        self.assertEqual(limit["anyOf"][1]["properties"]["window"]["const"], quota.FIXED_WINDOW)
        self.assertEqual(STATE_SCHEMA["properties"]["blocked_until"]["maximum"], quota.MAX_COUNT)
        doc = (ROOT / "docs" / "protocol" / "gvrun.quota.1.md").read_text(encoding="utf-8")
        status = (ROOT / "schemas" / "gvrun.status.0.json").read_text(encoding="utf-8")
        self.assertIn("más de %d días" % quota.STALE_DAYS, doc)
        self.assertIn("more than %d days ago" % quota.STALE_DAYS, status)
        for text in ("de 1 a %d" % quota.MAX_BLOCK, "Math.min(%d" % quota.MAX_BLOCK, "de 1 a %d" % quota.MAX_WINDOW):
            self.assertIn(text, doc)


class BlockTests(QuotaBase):
    def test_block_lengthens_and_never_shortens(self):
        self.quotas({"a": [lim(top=10)]})
        self.assertEqual(quota.block("a", 100, now=T0)["blocked_until"], T0 + 100)
        params = self.exhausted(now=T0 + 1)
        self.assertEqual((params["retry_after"], params["reason"], params["limit"]), (99, "block", "-"))
        self.assertEqual(quota.block("a", 10, now=T0 + 1)["blocked_until"], T0 + 100)
        self.assertEqual(self.state_of()["blocked_until"], T0 + 100)
        self.assertEqual(quota.block("a", 200, now=T0 + 1)["blocked_until"], T0 + 201)
        self.exhausted(now=T0 + 200)
        self.assertTrue(quota.take("a", now=T0 + 201)["granted"])
        self.assertEqual(quota.status("a", now=T0 + 201)["quotas"]["a"]["blocked_until"], None)

    def test_the_longest_reason_wins(self):
        self.quotas({"a": [lim(window=60, top=1)]})
        quota.take("a", now=T0)
        quota.block("a", 10, now=T0)
        self.assertEqual(self.exhausted(now=T0)["reason"], "limit")
        quota.block("a", 100, now=T0)
        self.assertEqual(self.exhausted(now=T0)["reason"], "block")

    def test_bad_seconds(self):
        self.quotas({"a": [lim()]})
        for seconds in (0, -1, 86401, True, 2.0, "2", None):
            with self.assertRaises(GvrunError) as cm:
                quota.block("a", seconds)
            self.assert_code(cm, "quota.bad_argument")
        self.assertEqual(quota.block("a", 86400, now=T0)["blocked_until"], T0 + 86400)


class WaitTests(QuotaBase):
    def setUp(self):
        super().setUp()
        self.quotas({"a": [lim(window=60, top=1)]})
        quota.take("a", now=T0)

    def waits(self):
        return sorted(registry.waiting_dir().glob("*.json")) if registry.waiting_dir().exists() else []

    def test_a_wait_that_fits_sleeps_and_takes(self):
        clock = Clock(T0)
        seen = []
        clock.during = lambda: seen.append([json.loads(p.read_text(encoding="utf-8")) for p in self.waits()])
        result = quota.take("a", wait=120, app="wmf", now=clock, sleep=clock.sleep)
        self.assertTrue(result["granted"])
        self.assertEqual(sum(clock.slept), 61)
        self.assertTrue(all(s <= quota.POLL_S for s in clock.slept))
        record = seen[0][0]
        self.assertEqual((record["schema"], record["resource"], record["app"], record["pid"]),
                         ("gvrun.wait/0", "quota:a", "wmf", os.getpid()))
        self.assertTrue(all(len(s) == 1 for s in seen))  # one record for the whole wait
        self.assertEqual(self.waits(), [])

    def test_a_wait_that_does_not_fit_fails_without_sleeping(self):
        clock = Clock(T0)
        params = self.exhausted(wait=60, now=clock, sleep=clock.sleep)
        self.assertEqual(params["retry_after"], 61)
        self.assertEqual(clock.slept, [])
        self.assertEqual(self.waits(), [])

    def test_a_fixed_now_with_a_wait_is_a_bad_argument(self):
        def sleep(seconds):
            self.fail("slept: the clock never moves, so the wait would never end")
        with self.assertRaises(GvrunError) as cm:
            quota.take("a", wait=120, now=T0, sleep=sleep)
        self.assert_code(cm, "quota.bad_argument")
        self.assertEqual(cm.exception.params["argument"], "now")
        self.assertEqual(self.waits(), [])
        self.exhausted(wait=0, now=T0)  # with no wait a fixed `now` is fine

    def test_a_wait_with_the_real_clock(self):
        self.quotas({"b": [lim(window=1, top=1)]})
        quota.take("b")
        started = time.monotonic()
        self.assertTrue(quota.take("b", wait=10)["granted"])
        self.assertGreater(time.monotonic() - started, 0.5)
        self.assertEqual(self.waits(), [])

    def test_a_cancelled_wait_removes_its_record(self):
        clock = Clock(T0)
        asks = []

        def cancel():
            asks.append(len(self.waits()))
            return len(asks) > 3
        with self.assertRaises(quota.WaitCancelled):
            quota.take("a", wait=120, should_cancel=cancel, now=clock, sleep=clock.sleep)
        self.assertEqual(asks[-1], 1)
        self.assertEqual(self.waits(), [])


class ErrorPathTests(QuotaBase):
    """R15.2: error paths of `quota.py`. All are invariants that already held (no fix)."""

    def test_a_table_that_is_not_an_object_is_bad_limits_of_json(self):
        """Invariant that already held."""
        with mock.patch("gvrun.quota_table.TABLE", []), self.assertRaises(GvrunError) as cm:
            quota.limits()
        self.assert_code(cm, "quota.bad_limits", "json")
        self.assertEqual(cm.exception.params["path"], str(quota_table.__file__))

    def test_a_day_whose_midnight_passed_before_the_clock_went_back_to_it(self):
        """Invariant that already held: Goose Bay went from 00:01 ADT back to 23:01 on 2010-11-07, so at 23:30 the
        local date is the 6th although the reset of the 7th (the first 00:00) has already passed."""
        self.quotas({"a": [lim(window=86400, top=1, reset={"at": "00:00", "tz": "America/Goose_Bay"})]})
        now = utc(2010, 11, 7, 3, 30)
        quota.take("a", now=now)
        self.assertEqual(self.state_of()["limits"]["requests/86400"], {"start": utc(2010, 11, 7, 3), "used": 1})
        self.assertEqual(self.exhausted(now=now)["retry_after"], utc(2010, 11, 8, 4) - now)

    def test_a_flock_that_fails_is_unavailable_with_its_reason_and_charges_nothing(self):
        """Invariant that already held."""
        self.quotas({"a": [lim()]})
        failure = OSError(errno.ENOLCK, "no locks left")
        with mock.patch("gvrun.quota.fcntl.flock", side_effect=failure), self.assertRaises(GvrunError) as cm:
            quota.take("a", now=T0)
        self.assert_code(cm, "quota.unavailable")
        self.assertEqual((cm.exception.params["path"], cm.exception.params["reason"]),
                         (str(paths.quota_lock_path("a")), "no locks left"))
        self.assertFalse(paths.quota_state_path("a").exists())

    def test_a_wait_record_that_cannot_be_written_does_not_stop_the_wait(self):
        """Invariant that already held."""
        self.quotas({"a": [lim(window=60, top=1)]})
        quota.take("a", now=T0)
        clock = Clock(T0)
        with mock.patch("gvrun.quota.fsutil.write_json", side_effect=OSError(errno.ENOSPC, "full")) as write:
            self.assertTrue(quota.take("a", wait=120, now=clock, sleep=clock.sleep)["granted"])
        write.assert_called_once()  # the wait record only; the state is written with `write_text`
        self.assertEqual(sum(clock.slept), 61)
        self.assertFalse(registry.waiting_dir().exists())


class LimitsTests(QuotaBase):
    """quotas.json and the table: one test per hostile record; each is quota.bad_limits with its field, and no quota
    is granted."""

    def bad(self, field, entries=None, raw=None):
        self.quotas(entries, raw)
        for call in (quota.limits, lambda: quota.take("a"), lambda: quota.take("ok"), lambda: quota.block("ok", 5),
                     quota.status):
            with self.assertRaises(GvrunError) as cm:
                call()
            self.assert_code(cm, "quota.bad_limits", field)
            self.assertEqual(cm.exception.params["path"], str(self.state / "quotas.json"))
        self.assertFalse(paths.quota_dir().exists())

    def test_the_values_of_the_research_document_load(self):
        text = (ROOT / "docs" / "research" / "quota-limits.md").read_text(encoding="utf-8")
        rows = re.findall(r"^\| `([^`]+)` \| (\w+) \| (\d+) \| ([\d ]+) \| (.+?) \|$",
                          text.split("Valores para `gvrun/quota_table.py`:")[1], re.M)
        entries = {}
        for name, unit, window, top, reset in rows:
            fixed = re.match(r"(\d\d:\d\d) `([^`]+)`", reset)
            entries.setdefault(name, []).append(lim(
                unit=unit, window=int(window), top=int("".join(top.split())), checked="2026-12-20",
                reset={"at": fixed.group(1), "tz": fixed.group(2)} if fixed else None,
                source="docs/research/quota-limits.md"))
        self.assertEqual(sorted(entries), ["cerebras.gpt-oss-120b", "cloudflare"])
        self.quotas(entries)
        found = quota.limits()
        self.assertEqual([(x["unit"], x["window"], x["max"]) for x in found["cerebras.gpt-oss-120b"]],
                         [("requests", 60, 5), ("tokens", 60, 30000), ("tokens", 3600, 1000000),
                          ("tokens", 86400, 1000000)])
        self.assertEqual(found["cloudflare"][0]["reset"], {"at": "00:00", "tz": "UTC"})
        self.assertTrue(quota.take("cloudflare", tokens=48826, now=T0)["granted"])
        self.assertEqual(self.exhausted("cloudflare", tokens=1, now=T0)["max"], 48826)

    def test_no_file_is_the_table_alone(self):
        self.assertEqual(quota.limits(), {})
        self.assertEqual(quota.status(), {"quotas": {}, "warnings": []})
        self.assertFalse(self.state.exists())  # pure reads create nothing

    def test_the_file_replaces_a_table_entry_whole_and_adds_names(self):
        table = {"schema": "gvrun.quotas/0", "quotas": {"a": {"limits": [lim(), lim(unit="tokens")]},
                                                       "b": {"limits": [lim(top=7)]}}}
        self.quotas({"a": [lim(top=5)], "c": [lim(top=9)]})
        with mock.patch("gvrun.quota_table.TABLE", table):
            found = quota.limits()
        self.assertEqual(sorted(found), ["a", "b", "c"])
        self.assertEqual([(x["unit"], x["max"]) for x in found["a"]], [("requests", 5)])
        self.assertEqual(found["b"][0]["max"], 7)

    def test_a_bad_table_is_bad_limits_with_its_path(self):
        table = {"schema": "gvrun.quotas/0", "quotas": {"a": {"limits": [lim(top=0)]}}}
        with mock.patch("gvrun.quota_table.TABLE", table):
            with self.assertRaises(GvrunError) as cm:
                quota.take("a")
        self.assert_code(cm, "quota.bad_limits", "quotas.a.limits[0].max")
        self.assertTrue(cm.exception.params["path"].endswith("quota_table.py"))

    def test_the_shipped_table_is_valid(self):
        with mock.patch("gvrun.quota_table.TABLE", SHIPPED_TABLE):
            found = quota.limits()
        self.assertEqual(sorted(found), ["cerebras.gpt-oss-120b", "cloudflare"])
        self.assertEqual([(x["unit"], x["window"], x["max"]) for x in found["cerebras.gpt-oss-120b"]],
                         [("requests", 60, 5), ("tokens", 60, 30000), ("tokens", 3600, 1000000),
                          ("tokens", 86400, 1000000)])
        (cloudflare,) = found["cloudflare"]
        self.assertEqual((cloudflare["window"], cloudflare["max"], cloudflare["reset"]),
                         (86400, 48826, {"at": "00:00", "tz": "UTC"}))
        for items in found.values():
            for item in items:
                self.assertRegex(item["checked"], r"^\d{4}-\d\d-\d\d$")
                self.assertTrue(item["source"])

    def test_unknown_fields_are_ignored(self):
        item = dict(lim(), note={"x": [1]})
        self.quotas(raw=json.dumps({"schema": "gvrun.quotas/0", "extra": 1,
                                    "quotas": {"a": {"limits": [item], "comment": "x"}}}))
        self.assertEqual(quota.limits()["a"][0]["max"], 3)

    def test_an_empty_list_of_limits_never_stops(self):
        self.quotas({"a": []})
        for _ in range(5):
            quota.take("a", tokens=10, now=T0)
        self.assertEqual(quota.status("a", now=T0)["quotas"]["a"]["spent"], {"requests": 5, "tokens": 50})

    def test_fifo(self):
        self.state.mkdir(parents=True)
        os.mkfifo(str(self.state / "quotas.json"))
        for call in (quota.limits, lambda: quota.take("a")):
            with self.assertRaises(GvrunError) as cm:
                call()
            self.assert_code(cm, "quota.bad_limits", "file")

    def test_bigger_than_64_kib(self):
        raw = json.dumps({"schema": "gvrun.quotas/0", "quotas": {"ok": {"limits": [lim()]}}, "pad": "x" * 65536})
        self.bad("file", raw=raw)

    def test_symlink(self):
        target = self.tmp / "real.json"
        target.write_text(json.dumps({"schema": "gvrun.quotas/0", "quotas": {"ok": {"limits": [lim()]}}}))
        self.state.mkdir(parents=True)
        os.symlink(str(target), str(self.state / "quotas.json"))
        for call in (quota.limits, lambda: quota.take("ok")):
            with self.assertRaises(GvrunError) as cm:
                call()
            self.assert_code(cm, "quota.bad_limits", "file")

    def test_folder(self):
        (self.state / "quotas.json").mkdir(parents=True)
        with self.assertRaises(GvrunError) as cm:
            quota.limits()
        self.assert_code(cm, "quota.bad_limits", "file")

    def test_not_utf8(self):
        self.bad("json", raw=b'{"schema": "gvrun.quotas/0", "quotas": {"ok": {"limits": []}}, "x": "\xff"}')

    def test_broken_json(self):
        self.bad("json", raw='{"schema": "gvrun.quotas/0", "quotas": {')

    def test_not_an_object(self):
        self.bad("json", raw="[]")

    def test_repeated_keys(self):
        self.bad("json", raw='{"schema": "gvrun.quotas/0", "quotas": {"ok": {"limits": []}, "ok": {"limits": []}}}')

    def test_too_deep(self):
        self.bad("json", raw='{"schema": "gvrun.quotas/0", "quotas": {"ok": {"limits": []}}, "x": %s%s}'
                 % ("[" * 20, "]" * 20))

    def test_far_too_deep(self):
        self.bad("json", raw="[" * 30000 + "]" * 30000)  # RecursionError in the parser, under 64 KiB

    def test_other_schema(self):
        self.bad("schema", raw=json.dumps({"schema": "gvrun.quotas/1", "quotas": {}}))

    def test_quotas_not_an_object(self):
        self.bad("quotas", raw=json.dumps({"schema": "gvrun.quotas/0", "quotas": []}))

    def test_bad_name(self):
        self.bad('quotas."a b"', {"ok": [lim()], "a b": [lim()]})

    def test_entry_not_an_object(self):
        self.bad("quotas.ok", raw=json.dumps({"schema": "gvrun.quotas/0", "quotas": {"ok": []}}))

    def test_limits_not_a_list(self):
        self.bad("quotas.ok.limits", raw=json.dumps({"schema": "gvrun.quotas/0", "quotas": {"ok": {"limits": {}}}}))

    def test_limit_not_an_object(self):
        self.bad("quotas.ok.limits[0]", {"ok": [3]})

    def test_unit(self):
        for unit in ("bytes", None, ["requests"], True):
            with self.subTest(unit=unit):
                self.bad("quotas.ok.limits[0].unit", {"ok": [lim(unit=unit)]})

    def test_types_of_max(self):
        for value in (True, 2.0, "2", None, [2]):
            with self.subTest(value=value):
                self.bad("quotas.ok.limits[0].max", {"ok": [lim(top=value)]})

    def test_types_of_window(self):
        for value in (True, 60.0, "60", None):
            with self.subTest(value=value):
                self.bad("quotas.ok.limits[0].window", {"ok": [lim(window=value)]})

    def test_ranges(self):
        for item, field in ((lim(top=0), "max"), (lim(top=-1), "max"), (lim(top=10 ** 12 + 1), "max"),
                            (lim(window=0), "window"), (lim(window=7 * 86400 + 1), "window")):
            with self.subTest(field=field, item=item):
                self.bad("quotas.ok.limits[0]." + field, {"ok": [item]})

    def test_bad_checked_date(self):
        for value in ("2026-02-30", "2026-1-01", "26-01-01", "2026-01-01T00:00", "", None, 20260101,
                      "２０２６-01-01"):
            with self.subTest(value=value):
                self.bad("quotas.ok.limits[0].checked", {"ok": [lim(checked=value)]})

    def test_checked_is_required(self):
        item = lim()
        del item["checked"]
        self.bad("quotas.ok.limits[0].checked", {"ok": [item]})

    def test_bad_source(self):
        for value in ("", "   ", None, 3, "a\nb", "x" * 1001):
            with self.subTest(value=value):
                self.bad("quotas.ok.limits[0].source", {"ok": [lim(source=value)]})

    def test_reset_with_another_window(self):
        self.bad("quotas.ok.limits[0].reset", {"ok": [lim(window=3600, reset={"at": "00:00", "tz": "UTC"})]})

    def test_reset_not_an_object(self):
        self.bad("quotas.ok.limits[0].reset", {"ok": [lim(window=86400, reset="00:00")]})

    def test_reset_at(self):
        for value in ("24:00", "0:00", "00:60", "00:00:00", None, 0, "١٢:00"):
            with self.subTest(value=value):
                self.bad("quotas.ok.limits[0].reset.at", {"ok": [lim(window=86400, reset={"at": value, "tz": "UTC"})]})

    def test_zone_that_does_not_exist(self):
        for value in ("Mars/Olympus_Mons", "../../etc/passwd", "/etc/localtime", "", None, 3, "UTC\x00", "x" * 101):
            with self.subTest(value=value):
                self.bad("quotas.ok.limits[0].reset.tz",
                         {"ok": [lim(window=86400, reset={"at": "00:00", "tz": value})]})

    def test_two_limits_with_the_same_unit_and_window(self):
        self.bad("quotas.ok.limits[1]", {"ok": [lim(top=3), lim(top=5)]})

    def test_limits_whose_state_could_not_be_read_back(self):
        # Worst case of the state, as written, within STATE_BUDGET (3/4 of MAX_STATE_BYTES): two weekly sliding
        # limits fit (and a fixed one), a third one does not; nor do eight sliding ones of an hour in 1 s buckets.
        weekly = [lim(window=604800), lim(unit="tokens", window=604800)]
        self.quotas({"ok": weekly + [lim(unit="tokens", window=86400, reset={"at": "00:00", "tz": "UTC"})]})
        self.assertEqual(len(quota.limits()["ok"]), 3)
        self.assertLessEqual(quota._state_bytes(quota.limits()["ok"]), quota.STATE_BUDGET)
        self.bad("quotas.ok.limits", {"ok": weekly + [lim(window=604740)]})
        self.bad("quotas.ok.limits", {"ok": [lim(window=w) for w in range(3600, 3600 - 8, -1)]})

    def test_one_bad_entry_stops_every_quota(self):
        self.bad("quotas.zz.limits[0].max", {"ok": [lim()], "zz": [lim(top=0)]})


class StateTests(QuotaBase):
    """The state file: one test per hostile record. Each counts as corrupt: `status` warns and does not crash, the
    next `take` rewrites it from scratch (what was spent before does not count) and grants."""

    def setUp(self):
        super().setUp()
        self.quotas({"a": [lim(window=60, top=2)]})
        self.path = paths.quota_state_path("a")
        self.path.parent.mkdir(parents=True)

    def good(self, **changes):
        data = {"schema": "gvrun.quota/1", "name": "a", "limits": {"requests/60": {"buckets": [[T0, 1]]}},
                "blocked_until": None, "spent": {"requests": 1, "tokens": 0}, "reset_at": None}
        data.update(changes)
        return data

    def corrupt(self, raw=None, data=None, make=None):
        if make is not None:
            make()
        else:
            if raw is None:
                raw = json.dumps(data)
            self.path.write_bytes(raw if isinstance(raw, bytes) else raw.encode("utf-8"))
        seen = quota.status(now=T0)
        self.assertTrue(seen["quotas"]["a"]["state_reset"])
        self.assertEqual(seen["warnings"], [{"code": "quota_state_reset",
                                             "params": {"name": "a", "path": str(self.path)}}])
        self.assertEqual(seen["quotas"]["a"]["limits"][0]["used"], 0)
        self.assertTrue(quota.take("a", now=T0)["granted"])
        self.assertTrue(quota.take("a", now=T0)["granted"])  # what was there before does not count
        self.assertFalse(self.path.is_symlink())
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(js.errors(data, STATE_SCHEMA, STATE_SCHEMA), [])
        self.assertEqual((data["limits"]["requests/60"], data["reset_at"]), ({"buckets": [[T0, 2]]}, T0))
        self.assertTrue(quota.status(now=T0)["quotas"]["a"]["state_reset"])  # still said while it can matter
        later = quota.status(now=T0 + 86400)
        self.assertEqual((later["quotas"]["a"]["state_reset"], later["warnings"]), (False, []))

    def test_a_valid_state_is_not_reset(self):
        self.path.write_text(json.dumps(self.good()), encoding="utf-8")
        seen = quota.status(now=T0)
        self.assertEqual((seen["quotas"]["a"]["state_reset"], seen["warnings"]), (False, []))
        self.assertEqual(seen["quotas"]["a"]["limits"][0]["used"], 1)
        quota.take("a", now=T0)
        self.exhausted(now=T0)

    def test_unknown_fields_are_ignored(self):
        self.path.write_text(json.dumps(self.good(extra=[1], limits={"requests/60": {"buckets": [[T0, 2]],
                                                                                       "x": 1}})))
        self.exhausted(now=T0)

    def test_fifo(self):
        self.corrupt(make=lambda: os.mkfifo(str(self.path)))

    def test_bigger_than_the_cap(self):
        self.corrupt(raw=json.dumps(self.good(pad="x" * quota.MAX_STATE_BYTES)))

    def test_symlink(self):
        target = self.tmp / "elsewhere.json"
        target.write_text(json.dumps(self.good()), encoding="utf-8")
        self.corrupt(make=lambda: os.symlink(str(target), str(self.path)))
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), self.good())  # the target is untouched

    def test_not_utf8(self):
        self.corrupt(raw=json.dumps(self.good(note="NOTE")).encode("utf-8").replace(b"NOTE", b"\xff\xfe"))

    def test_broken_json(self):
        self.corrupt(raw=json.dumps(self.good())[:-5])

    def test_repeated_keys(self):
        self.corrupt(raw=json.dumps(self.good())[:-1] + ', "name": "a"}')

    def test_too_deep(self):
        self.corrupt(raw=json.dumps(self.good())[:-1] + ', "x": %s%s}' % ("[" * 20, "]" * 20))

    def test_not_an_object(self):
        self.corrupt(raw="[1]")

    def test_other_schema(self):
        self.corrupt(data=self.good(schema="gvrun.quota/0"))

    def test_other_name(self):
        self.corrupt(data=self.good(name="b"))

    def test_types_of_a_bucket(self):
        for value in (True, 2.0, "2", None):
            with self.subTest(value=value):
                self.corrupt(data=self.good(limits={"requests/60": {"buckets": [[T0, value]]}}))
                self.path.unlink()

    def test_shapes_of_a_bucket(self):
        for buckets in ([[T0]], [[T0, 1, 2]], [T0], {"x": 1}, [[-1, 1]], [[T0, -1]], [[T0, 2 ** 53 + 1]]):
            with self.subTest(buckets=buckets):
                self.corrupt(data=self.good(limits={"requests/60": {"buckets": buckets}}))
                self.path.unlink()

    def test_fixed_record(self):
        for record in ({"start": T0}, {"start": "x", "used": 1}, {"start": T0, "used": True}, {"start": -1, "used": 0},
                       []):
            with self.subTest(record=record):
                self.corrupt(data=self.good(limits={"requests/60": record}))
                self.path.unlink()

    def test_bad_key(self):
        for key in ("bytes/60", "requests/0", "requests/60/", "requests"):
            with self.subTest(key=key):
                self.corrupt(data=self.good(limits={key: {"buckets": []}}))
                self.path.unlink()

    def test_bad_blocked_until(self):
        for value in ("x", -1, 1.5, True):
            with self.subTest(value=value):
                self.corrupt(data=self.good(blocked_until=value))
                self.path.unlink()

    def test_bad_spent(self):
        for value in (None, {"requests": 1}, {"requests": 1, "tokens": -1}, {"requests": 1.0, "tokens": 0}):
            with self.subTest(value=value):
                self.corrupt(data=self.good(spent=value))
                self.path.unlink()

    def test_bad_reset_at(self):
        self.corrupt(data=self.good(reset_at="yesterday"))

    def test_a_folder_cannot_be_rewritten(self):
        self.path.mkdir()
        self.assertTrue(quota.status(now=T0)["quotas"]["a"]["state_reset"])
        with self.assertRaises(GvrunError) as cm:
            quota.take("a", now=T0)
        self.assert_code(cm, "quota.unavailable")

    def test_block_rewrites_a_corrupt_state(self):
        self.path.write_text("{", encoding="utf-8")
        quota.block("a", 50, now=T0)
        data = self.state_of()
        self.assertEqual((data["blocked_until"], data["reset_at"]), (T0 + 50, T0))

    def test_a_week_of_buckets_is_read_back(self):
        # Two weekly limits charged once a minute for a week: 10081 buckets of 60 s each. Written indented the file
        # passed MAX_STATE_BYTES, read back as corrupt, and the quota was granted again whole.
        self.quotas({"a": [lim(window=604800, top=100000), lim(unit="tokens", window=604800, top=10 ** 9)]})
        first = T0 - 604800
        buckets = [[t, 1] for t in range(first, T0, 60)]
        self.assertEqual(len(buckets), 10080)
        data = self.good(limits={"requests/604800": {"buckets": buckets},
                                 "tokens/604800": {"buckets": [[t, 1000] for t, _ in buckets]}},
                         spent={"requests": 10080, "tokens": 10080000})
        self.path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        self.assertTrue(quota.take("a", tokens=1000, now=T0)["granted"])  # bucket 10081
        self.assertLess(self.path.stat().st_size, quota.MAX_STATE_BYTES)
        seen = quota.status(now=T0)
        self.assertEqual((seen["quotas"]["a"]["state_reset"], seen["warnings"]), (False, []))
        self.assertEqual([row["used"] for row in seen["quotas"]["a"]["limits"]], [10081, 10081000])
        self.assertEqual(len(self.state_of()["limits"]["requests/604800"]["buckets"]), 10081)

    def test_a_state_too_big_to_read_back_is_not_written(self):
        path = paths.quota_state_path("b")
        records = {"requests/604800": {"buckets": [[T0 + i, 10 ** 12] for i in range(quota.MAX_STATE_BYTES // 20)]}}
        state = quota._empty("b")
        with self.assertRaises(GvrunError) as cm:
            quota._write_state("b", state, records)
        self.assert_code(cm, "quota.unavailable")
        self.assertIn("more than %d" % quota.MAX_STATE_BYTES, cm.exception.params["reason"])
        self.assertFalse(path.exists())
        self.assertEqual([p.name for p in path.parent.iterdir()], [])  # no temporary file left


class StatusTests(QuotaBase):
    def test_status_reads_without_creating(self):
        self.quotas({"b": [lim(top=4, checked="2026-01-01")],
                     "a": [lim(unit="tokens", window=86400, top=50, reset={"at": "00:00", "tz": "UTC"})]})
        seen = quota.status(now=T0)
        self.assertEqual(list(seen["quotas"]), ["a", "b"])
        self.assertFalse(paths.quota_dir().exists())
        quota.take("b", now=T0)
        quota.block("b", 30, now=T0)
        row = quota.status("b", now=T0)["quotas"]["b"]
        self.assertEqual(row["blocked_until"], T0 + 30)
        self.assertEqual({k: row["limits"][0][k] for k in ("unit", "window", "max", "reset", "used", "stale",
                                                          "checked", "source")},
                         {"unit": "requests", "window": 60, "max": 4, "reset": None, "used": 1, "stale": True,
                          "checked": "2026-01-01", "source": "test"})
        self.assertFalse(quota.status("a", now=T0)["quotas"]["a"]["limits"][0]["stale"])
        self.assertEqual(sorted(p.name for p in paths.quota_dir().iterdir()), ["b.json", "b.lock"])


WORKER = (  # takes quota "q" until the stop file appears; prints how many it got
    "import os, sys, time\n"
    "from gvrun import quota\n"
    "from gvrun.errors import GvrunError\n"
    "got = 0\n"
    "while not os.path.exists(sys.argv[1]):\n"
    "    try:\n"
    "        quota.take('q')\n"
    "        got += 1\n"
    "    except GvrunError as exc:\n"
    "        if exc.code != 'quota.exhausted':\n"
    "            raise\n"
    "    time.sleep(0.003)\n"
    "print(got, flush=True)\n")


class InvariantTests(QuotaBase):
    """Invariant 19: with several processes asking at once, what is granted inside a window never exceeds `max`."""
    K = 4
    M = 40

    def setUp(self):
        super().setUp()
        self.quotas({"q": [lim(window=86400, top=self.M)]})  # sliding, nothing leaves during the test
        self.stop = self.tmp / "stop"

    def spawn(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        proc = subprocess.Popen([sys.executable, "-c", WORKER, str(self.stop)], stdout=subprocess.PIPE, text=True,
                                cwd=str(ROOT), env=env, start_new_session=True)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait)
        self.addCleanup(self._kill, proc.pid)
        return proc

    @staticmethod
    def _kill(pgid):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass

    def used(self):
        try:
            data = json.loads(paths.quota_state_path("q").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return 0
        return sum(n for _, n in data["limits"]["requests/86400"]["buckets"])

    def wait_until(self, test, what):
        deadline = time.monotonic() + 60
        while not test():
            self.assertLess(time.monotonic(), deadline, what)
            time.sleep(0.005)

    def finish(self, procs):
        time.sleep(0.3)  # every process keeps asking, and being refused, for a while
        self.stop.write_text("", encoding="utf-8")
        got = []
        for proc in procs:
            out, _ = proc.communicate(timeout=60)
            self.assertEqual(proc.returncode, 0)
            got.append(int(out.strip()))
        return got

    def test_k_processes_get_exactly_m(self):
        procs = [self.spawn() for _ in range(self.K)]
        self.wait_until(lambda: self.used() >= self.M, "the quota was never used up")
        got = self.finish(procs)
        self.assertEqual(sum(got), self.M)
        self.assertEqual(self.used(), self.M)

    def test_the_state_deleted_halfway_only_restarts_the_count(self):
        # The state is deleted while holding the quota's own lock (the file every `take` locks, never replaced), so no
        # take is in the middle of a read-check-write: `before` is exactly what was granted until then. Deleting it
        # can only start a new count (that is the documented reset, point 8), so the processes then get exactly M
        # more: never a grant counted twice nor lost, and never more than M in each count.
        procs = [self.spawn() for _ in range(self.K)]
        self.wait_until(lambda: self.used() >= 10, "nothing was granted")
        fd = os.open(str(paths.quota_lock_path("q")), os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            before = self.used()
            paths.quota_state_path("q").unlink()
        finally:
            os.close(fd)
        self.assertTrue(10 <= before <= self.M, before)
        self.wait_until(lambda: self.used() >= self.M, "the quota was never used up again")
        got = self.finish(procs)
        self.assertEqual(sum(got), before + self.M)
        self.assertEqual(self.used(), self.M)


if __name__ == "__main__":
    unittest.main()
