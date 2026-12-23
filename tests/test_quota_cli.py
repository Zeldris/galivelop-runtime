"""R13.1 tramo B: `gvrun quota take|block|status` (exit codes 0, 75, 125 and 128+N, one JSON object with --json),
waits on ``quota:<name>`` (gvrun.wait/0 and `status._waits`), and quotas in `gvrun status` and `gvrun doctor`."""
import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import time
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from gvrun import doctor, fsutil, hold, i18n, paths, quota, quota_cli, registry, status
from tests import jsonschema_lite as js
from tests.test_quota import ROOT, T0, Clock, QuotaBase, lim, without_shipped_table
from tests.test_status import SCHEMA as STATUS_SCHEMA
from tests.test_status import StatusBase

WAIT_SCHEMA = json.loads((ROOT / "schemas" / "gvrun.wait.0.json").read_text(encoding="utf-8"))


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
        code, out, _ = run()
        self.assertEqual(code, 125)
        self.assertIn("gvrun quota take", out)  # 125 because there is no command: it prints the usage
        code, out, _ = run("--help")
        self.assertEqual(code, 0)
        self.assertIn("gvrun quota take", out)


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


class UnexpectedEndTests(QuotaBase):
    """One JSON object also when something that is not a `GvrunError` ends the command."""

    def setUp(self):
        super().setUp()
        self.quotas({"a": [lim()]})

    def test_another_exception_is_125_with_the_error_as_json(self):
        for target, argv, keys in (
                ("take", ["take", "a"], ["error", "granted", "name", "reason", "retry_after"]),
                ("block", ["block", "a", "--for", "5"], ["error"]), ("status", ["status"], ["error"])):
            with mock.patch("gvrun.quota." + target, side_effect=RuntimeError("boom")):
                try:
                    code, report, err = as_json(*argv)
                except RuntimeError:
                    self.fail("%s: the exception left main" % target)
            self.assertEqual((code, err, sorted(report)), (125, "", keys), target)
            self.assertEqual(report["error"]["code"], "quota.internal")
            self.assertIn("RuntimeError: boom", report["error"]["message"])
            self.assertIsNone(report.get("reason"), target)  # the protocol: "limit", "block" or null

    def test_ctrl_c_is_130_with_the_error_as_json_and_dies_by_sigint(self):
        for target, argv in (("block", ["block", "a", "--for", "5"]), ("status", ["status"])):
            with mock.patch("gvrun.quota." + target, side_effect=KeyboardInterrupt), \
                    mock.patch.object(hold, "_die_by") as die:
                try:
                    code, report, _ = as_json(*argv)
                except KeyboardInterrupt:
                    self.fail("%s: Ctrl-C left main" % target)
            self.assertEqual((code, report["error"]["code"]), (130, "quota.interrupted"), target)
            die.assert_called_once_with(signal.SIGINT)


class ErrorPathTests(QuotaBase):
    """R15.2: error paths of `quota_cli.py`. All are invariants that already held (no fix)."""

    def setUp(self):
        super().setUp()
        self.quotas({"a": [lim(top=1, window=60)]})

    def test_a_wait_made_of_the_allowed_characters_that_is_no_number_is_usage(self):
        """Invariant that already held."""
        for text in ("1.2.3", "e", "+."):
            code, report, _ = as_json("take", "a", "--wait", text, "--lang", "en")
            self.assertEqual((code, report["error"]["code"]), (125, "quota.usage"), text)
            self.assertIn("--wait", report["error"]["message"])
            self.assertIn(text, report["error"]["message"])
        self.assertFalse((self.state / "quota").exists())

    def test_the_first_signal_cancels_the_wait_with_128_plus_its_number(self):
        """Invariant that already held. In this process (the real one dies by the signal and saves no coverage):
        the signals arrive during the sleep and `hold._die_by` is replaced."""
        quota.take("a")
        # Our own handlers while the test runs: a regression fails here instead of killing the whole run.
        for sig in quota_cli.CANCEL_SIGNALS:
            self.addCleanup(signal.signal, sig, signal.signal(sig, lambda signo, frame: None))
        before = {s: signal.getsignal(s) for s in quota_cli.CANCEL_SIGNALS}

        def sleep(seconds):
            signal.raise_signal(signal.SIGHUP)
            signal.raise_signal(signal.SIGINT)  # only the first one counts

        with mock.patch("gvrun.quota.time.sleep", sleep), mock.patch("gvrun.quota_cli.hold._die_by") as die:
            code, report, err = as_json("take", "a", "--wait", "120", "--lang", "en")
        self.assertEqual((code, err), (128 + signal.SIGHUP, ""))
        self.assertEqual((report["granted"], report["error"]["code"], report["error"]["params"]["signal"]),
                         (False, "quota.cancelled", "SIGHUP"))
        self.assertEqual((report["retry_after"], report["reason"]), (None, None))
        die.assert_called_once_with(signal.SIGHUP)
        self.assertEqual({s: signal.getsignal(s) for s in quota_cli.CANCEL_SIGNALS}, before)
        self.assertEqual(list(registry.waiting_dir().glob("*.json")), [])

    def test_status_as_text_and_json_shows_the_warning_of_a_corrupt_state(self):
        """Invariant that already held."""
        paths.quota_dir().mkdir(parents=True)
        paths.quota_state_path("a").write_text("{", encoding="utf-8")
        code, report, _ = as_json("status")
        self.assertEqual((code, [w["code"] for w in report["warnings"]]), (0, ["status.quota_state_reset"]))
        code, out, _ = run("status", "--lang", "en")
        self.assertEqual(code, 0)
        warning = i18n.t("status.quota_state_reset", "en", name="a", path=str(paths.quota_state_path("a")))
        self.assertIn(i18n.t("status.warnings", "en") + "\n- " + warning, out)


class TextNumberTests(QuotaBase):
    """The texts take their numbers from the constants."""

    def test_help_takes_the_longest_block(self):
        with mock.patch("gvrun.quota.MAX_BLOCK", 123):
            for lang, text in (("en", "(1 to 123)"), ("es", "de 1 a 123")):
                with mock.patch.dict(os.environ, {"GALIVELOP_LANG": lang}):
                    self.assertIn(text, run("--help")[1])

    def test_status_and_doctor_take_the_stale_days(self):
        self.quotas({"a": [lim(checked="2020-01-01")]})
        with mock.patch("gvrun.quota.STALE_DAYS", 45):
            for lang, text in (("en", "more than 45 days ago"), ("es", "más de 45 días")):
                self.assertIn(text, run("status", "--lang", lang)[1])
                _, warnings = doctor._quotas(now=T0)
                self.assertIn(text, i18n.t(warnings[0]["code"], lang, **warnings[0]["params"]))


class CommandLineTests(QuotaBase):
    def child(self, *argv, stdout=subprocess.PIPE):
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        env.pop("PYTHONUNBUFFERED", None)  # a closed pipe only shows on the flush on exit with a buffered stdout
        proc = subprocess.Popen([sys.executable, "-m", "gvrun", "quota", *argv], stdout=stdout,
                                stderr=subprocess.PIPE, text=True, cwd=str(ROOT), env=env, start_new_session=True)

        def kill():
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
            proc.communicate()

        self.addCleanup(kill)
        return proc

    def test_a_closed_pipe_on_stdout_does_not_change_the_exit_code(self):
        self.quotas({"a": [lim(top=1)]})
        for argv, expected in ((["status", "--json"], 0), (["take", "a", "--json"], 0),
                               (["take", "a", "--json"], 75), (["--help"], 0)):
            read, write = os.pipe()
            os.close(read)
            try:
                proc = self.child(*argv, stdout=write)
            finally:
                os.close(write)
            _, err = proc.communicate(timeout=30)
            self.assertEqual((proc.returncode, err), (expected, ""), argv)

    def test_python_m_gvrun_quota_reaches_the_command(self):
        self.quotas({"a": [lim(top=1)]})
        for expected in (0, 75):
            proc = self.child("take", "a", "--json")
            out, _ = proc.communicate(timeout=30)
            self.assertEqual(proc.returncode, expected, out)
            report = json.loads(out)
            self.assertEqual(report["granted"], expected == 0)
            if expected:
                self.assertEqual(report["error"]["code"], "quota.exhausted")

    def test_a_signal_cancels_the_wait_and_the_process_dies_by_it_and_removes_the_wait(self):
        self.quotas({"a": [lim()]})
        quota.block("a", 100)
        proc = self.child("take", "a", "--wait", "300", "--json")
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
            raw = json.dumps({"schema": "gvrun.quotas/0",
                              "quotas": {name: {"limits": items} for name, items in (entries or {}).items()}})
        paths.quotas_path().write_text(raw, encoding="utf-8")

    def plant_wait(self, resource, name=None):
        pid = os.getpid()
        record = {"schema": "gvrun.wait/0", "app": "x", "pid": pid, "pidStart": registry.pid_start(pid),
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
        with mock.patch("gvrun.quota.time.time", clock):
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
        paths.quota_state_path("a").write_text('{"schema": "gvrun.quota/1", "name": "a", "limits": 3}')
        report = status.collect()
        self.assertEqual(self.codes(report), ["status.quota_state_reset"])
        self.assertTrue(report["quotas"]["a"]["state_reset"])
        self.assertIn("quota a", status.render(report, "en"))
        self.assertEqual(js.errors(report, STATUS_SCHEMA, STATUS_SCHEMA), [])

    def test_doctor_makes_broken_limits_a_problem(self):
        self.quotas_file(raw='{"schema": "gvrun.quotas/0", "quotas": {"a": {"limits": [{"unit": "x"}]}}}')
        report = doctor.diagnose(self.tmp / "data")
        self.assertIn("doctor.bad_quotas", [p["code"] for p in report["problems"]])
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(doctor.main(["doctor", "--data", str(self.tmp / "data"), "--json"]), 1)

    def test_doctor_warns_of_a_stale_limit_without_changing_the_exit_code(self):
        self.quotas_file({"a": [lim(checked="2020-01-01")], "b": [lim()]})
        with mock.patch("gvrun.doctor.time.time", return_value=T0):
            report = doctor.diagnose(self.tmp / "data")
            out = io.StringIO()
            with redirect_stdout(out):
                code = doctor.main(["doctor", "--data", str(self.tmp / "data"), "--json"])
        self.assertEqual(report["problems"], [])
        self.assertEqual([(w["code"], w["params"]["name"]) for w in report["warnings"]], [("doctor.quota_stale", "a")])
        self.assertEqual(code, 0)
        self.assertIn("2020-01-01", doctor.render(report, "en"))
