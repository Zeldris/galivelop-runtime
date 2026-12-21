"""R13.1 tramo B: `grun quota take|block|status` (exit codes 0, 75, 125 and 128+N, one JSON object with --json),
waits on ``quota:<name>`` (grun.wait/0 and `status._waits`), and quotas in `grun status` and `grun doctor`."""
import io
import json
import os
import signal
import subprocess
import sys
import time
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from grun import doctor, fsutil, paths, quota, quota_cli, registry, status
from tests import jsonschema_lite as js
from tests.test_quota import ROOT, T0, Clock, QuotaBase, lim, without_shipped_table
from tests.test_status import SCHEMA as STATUS_SCHEMA
from tests.test_status import StatusBase

WAIT_SCHEMA = json.loads((ROOT / "schemas" / "grun.wait.0.json").read_text(encoding="utf-8"))


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = quota_cli.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def as_json(*argv):
    code, out, err = run(*argv, "--json")
    return code, json.loads(out), err


class TakeTests(QuotaBase):
    def setUp(self):
        super().setUp()
        self.quotas({"a": [lim(top=1, window=60)]})

    def test_granted_is_0_with_the_spent(self):
        code, report, err = as_json("take", "a", "--tokens", "5")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(report, {"granted": True, "name": "a", "spent": {"requests": 1, "tokens": 5},
                                  "retry_after": None, "reason": None})

    def test_exhausted_is_75_with_retry_after_and_reason(self):
        self.assertEqual(run("take", "a")[0], 0)
        code, report, _ = as_json("take", "a")
        self.assertEqual(code, 75)
        self.assertEqual((report["granted"], report["error"]["code"], report["reason"]),
                         (False, "quota.exhausted", "limit"))
        self.assertTrue(1 <= report["retry_after"] <= 61, report)

    def test_blocked_is_75_with_reason_block(self):
        self.assertEqual(run("block", "a", "--for", "30")[0], 0)
        code, report, _ = as_json("take", "a")
        self.assertEqual((code, report["reason"], report["error"]["code"]), (75, "block", "quota.exhausted"))

    def test_exhausted_without_json_says_why_on_stderr(self):
        run("take", "a")
        code, out, err = run("take", "a", "--lang", "en")
        self.assertEqual((code, out), (75, ""))
        self.assertIn("quota a is exhausted", err)

    def test_unknown_quota_is_125(self):
        code, report, _ = as_json("take", "nope")
        self.assertEqual((code, report["error"]["code"], report["granted"]), (125, "quota.unknown", False))
        self.assertEqual((report["retry_after"], report["reason"]), (None, None))

    def test_bad_usage_is_125_with_a_json_object(self):
        for argv in (["take", "a", "--tokens", "x"], ["take", "a", "--tokens", "-1"], ["take", "a", "--wait", "nan"],
                     ["take", "a", "--wait", "-1"], ["take"], ["take", "a", "--bogus"], ["nope", "a"]):
            code, report, _ = as_json(*argv)
            self.assertEqual((code, report["error"]["code"], report["granted"]), (125, "quota.usage", False), argv)
        self.assertFalse((self.state / "quota").exists())  # nothing was taken

    def test_no_arguments_is_125_and_help_is_0(self):
        self.assertEqual(run()[0], 125)
        code, out, _ = run("--help")
        self.assertEqual(code, 0)
        self.assertIn("grun quota take", out)


class BlockTests(QuotaBase):
    def test_block_is_0_with_the_end(self):
        self.quotas({"a": [lim()]})
        before = time.time()
        code, report, _ = as_json("block", "a", "--for", "10")
        self.assertEqual((code, report["name"]), (0, "a"))
        self.assertTrue(before + 10 <= report["blocked_until"] <= time.time() + 11)

    def test_bad_seconds_are_125(self):
        self.quotas({"a": [lim()]})
        for argv in (["block", "a", "--for", "0"], ["block", "a", "--for", "86401"], ["block", "a"],
                     ["block", "a", "--for", "1.5"]):
            code, report, _ = as_json(*argv)
            self.assertEqual((code, list(report), report["error"]["code"]), (125, ["error"], "quota.usage"), argv)


class StatusCommandTests(QuotaBase):
    def test_status_lists_the_limits_and_creates_nothing(self):
        self.quotas({"a": [lim(top=5)]})
        code, report, _ = as_json("status")
        self.assertEqual(code, 0)
        row = report["quotas"]["a"]["limits"][0]
        self.assertEqual((row["used"], row["max"], row["stale"]), (0, 5, False))
        self.assertEqual(sorted(p.name for p in self.state.iterdir()), ["quotas.json"])  # D-15

    def test_status_of_one_and_text(self):
        self.quotas({"a": [lim(top=5)], "b": [lim()]})
        run("take", "a")
        code, report, _ = as_json("status", "a")
        self.assertEqual((code, list(report["quotas"])), (0, ["a"]))
        code, out, _ = run("status", "--lang", "en")
        self.assertIn("requests: 1 of 5 in 60 s", out)

    def test_broken_limits_are_125(self):
        self.quotas(raw="{")
        code, report, _ = as_json("status")
        self.assertEqual((code, report["error"]["code"]), (125, "quota.bad_limits"))


class CommandLineTests(QuotaBase):
    def child(self, *argv):
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        return subprocess.Popen([sys.executable, "-m", "grun", "quota", *argv], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, cwd=str(ROOT), env=env)

    def test_python_m_grun_quota_reaches_the_command(self):
        self.quotas({"a": [lim(top=1)]})
        for expected in (0, 75):
            proc = self.child("take", "a", "--json")
            out, _ = proc.communicate(timeout=30)
            self.assertEqual(proc.returncode, expected, out)
            self.assertEqual(json.loads(out)["granted"], expected == 0)

    def test_a_signal_cancels_the_wait_and_the_process_dies_by_it_and_removes_the_wait(self):
        self.quotas({"a": [lim()]})
        quota.block("a", 100)
        proc = self.child("take", "a", "--wait", "300", "--json")
        self.addCleanup(proc.kill)
        waiting = self.state / "waiting"
        deadline = time.monotonic() + 20
        while not (waiting.is_dir() and any(waiting.iterdir())) and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(any(waiting.iterdir()), "no wait record")
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, -signal.SIGTERM)  # killed by the signal (a shell loop stops on it), not exit 143
        self.assertEqual(json.loads(out)["error"]["code"], "quota.cancelled")
        self.assertEqual(list(waiting.iterdir()), [])


class QuotaStatusBase(StatusBase):
    def setUp(self):
        super().setUp()
        without_shipped_table(self)

    def quotas_file(self, entries=None, raw=None):
        paths.state_dir().mkdir(parents=True, exist_ok=True)
        if raw is None:
            raw = json.dumps({"schema": "grun.quotas/0",
                              "quotas": {name: {"limits": items} for name, items in (entries or {}).items()}})
        paths.quotas_path().write_text(raw, encoding="utf-8")

    def plant_wait(self, resource, name=None):
        pid = os.getpid()
        record = {"schema": "grun.wait/0", "app": "x", "pid": pid, "pidStart": registry.pid_start(pid),
                  "resource": resource, "entry": None, "since": "2026-01-01T00:00:00Z"}
        fsutil.write_json(registry.waiting_dir() / (name or "%d-w.json" % pid), record, mode=0o600)
        return record


class QuotaWaitTests(QuotaStatusBase):
    def test_the_wait_schema_takes_quota_names_and_still_refuses_hostile_ones(self):
        record = self.plant_wait("quota:groq.llama-3")
        self.assertEqual(js.errors(record, WAIT_SCHEMA, WAIT_SCHEMA), [])
        for bad in ("quota:", "quota:../x", "quota:.hidden", "x:y", "quota:quota:a", "QUOTA:a", "quota:a/b"):
            self.assertNotEqual(js.errors(dict(record, resource=bad), WAIT_SCHEMA, WAIT_SCHEMA), [], bad)

    def test_status_waits_take_quota_names_and_drop_hostile_ones(self):
        self.plant_wait("quota:groq", "1-a.json")
        for i, bad in enumerate(("quota:", "quota:../x", "x:y", "quota:quota:a", "quota:a/b", 7)):
            self.plant_wait(bad, "%d-b%d.json" % (os.getpid(), i))
        self.assertEqual(list(status._waits()), ["quota:groq"])

    def test_a_wait_of_take_is_shown_under_its_quota(self):
        self.quotas_file({"a": [lim()]})
        quota.block("a", 50, now=T0)
        clock = Clock(T0)
        seen = []

        def look():
            report = status.collect()
            seen.append(report)
            records = [w["record"] for w in registry.waits()]
            self.assertEqual([js.errors(r, WAIT_SCHEMA, WAIT_SCHEMA) for r in records], [[]])

        clock.during = look
        with mock.patch("grun.quota.time.time", clock):
            quota.take("a", wait=100, app="wmf", now=clock, sleep=clock.sleep)
        report = seen[0]
        self.assertEqual(js.errors(report, STATUS_SCHEMA, STATUS_SCHEMA), [])
        waits = report["quotas"]["a"]["waits"]
        self.assertEqual([(w["resource"], w["app"]) for w in waits], [("quota:a", "wmf")])
        self.assertIn("quota:a", status.render(report, "en"))
        self.assertEqual(self.wait_files(), [])


class StatusAndDoctorTests(QuotaStatusBase):
    def test_status_has_the_quotas_and_is_a_pure_read(self):
        self.quotas_file({"a": [lim(top=4)]})
        report = status.collect()
        self.assertEqual(js.errors(report, STATUS_SCHEMA, STATUS_SCHEMA), [])
        self.assertEqual(report["quotas"]["a"]["limits"][0]["max"], 4)
        self.assertEqual(report["quotas"]["a"]["waits"], [])
        self.assertEqual(sorted(p.name for p in paths.state_dir().iterdir()), ["quotas.json"])
        code, out, _ = self.run_main("--json")
        self.assertEqual((code, json.loads(out)["quotas"]["a"]["spent"]), (0, {"requests": 0, "tokens": 0}))

    def test_broken_or_hostile_limits_are_a_status_warning_not_a_failure(self):
        paths.state_dir().mkdir(parents=True)
        os.mkfifo(paths.quotas_path())  # opened without blocking: it cannot hang status
        report = status.collect()
        self.assertEqual(js.errors(report, STATUS_SCHEMA, STATUS_SCHEMA), [])
        self.assertEqual(report["quotas"], {})
        self.assertEqual(self.codes(report), ["status.bad_quotas"])
        self.assertEqual(report["warnings"][0]["params"]["field"], "file")

    def test_a_corrupt_state_is_the_warning_quota_state_reset(self):
        self.quotas_file({"a": [lim()]})
        paths.quota_state_path("a").parent.mkdir(parents=True)
        paths.quota_state_path("a").write_text('{"schema": "grun.quota/1", "name": "a", "limits": 3}')
        report = status.collect()
        self.assertEqual(self.codes(report), ["status.quota_state_reset"])
        self.assertTrue(report["quotas"]["a"]["state_reset"])
        self.assertIn("quota a", status.render(report, "en"))
        self.assertEqual(js.errors(report, STATUS_SCHEMA, STATUS_SCHEMA), [])

    def test_doctor_makes_broken_limits_a_problem(self):
        self.quotas_file(raw='{"schema": "grun.quotas/0", "quotas": {"a": {"limits": [{"unit": "x"}]}}}')
        report = doctor.diagnose(self.tmp / "data")
        self.assertIn("doctor.bad_quotas", [p["code"] for p in report["problems"]])
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(doctor.main(["doctor", "--data", str(self.tmp / "data"), "--json"]), 1)

    def test_doctor_warns_of_a_stale_limit_without_changing_the_exit_code(self):
        self.quotas_file({"a": [lim(checked="2020-01-01")], "b": [lim()]})
        with mock.patch("grun.doctor.time.time", return_value=T0):
            report = doctor.diagnose(self.tmp / "data")
            out = io.StringIO()
            with redirect_stdout(out):
                code = doctor.main(["doctor", "--data", str(self.tmp / "data"), "--json"])
        self.assertEqual(report["problems"], [])
        self.assertEqual([(w["code"], w["params"]["name"]) for w in report["warnings"]], [("doctor.quota_stale", "a")])
        self.assertEqual(code, 0)
        self.assertIn("2020-01-01", doctor.render(report, "en"))
