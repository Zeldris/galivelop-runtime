"""R12.2: `gvrun hold gpu -- <orden>` (D-22, docs/tasks/R12.2.md): it takes `gpu`, runs the order as a child that
inherits the lock, and never eats its exit code (invariant 18). R12.4: `gvrun hold <recurso>[,<recurso>...]`
(docs/tasks/R12.4.md, point 4): every known resource, one --timeout for all, the slots inherited (invariant 3)."""
import contextlib
import errno
import io
import json
import locale
import os
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

from gvrun import hold, machine_lock, paths, slots
from tests.fake_ollama import FakeOllama
from tests.test_machine_lock import ROOT, LockBase

PY = sys.executable
# The order prints whether the machine lock is busy (seen from a new descriptor) and the holder record.
SHOW_LOCK = ("import json; from gvrun import machine_lock as m; "
             "print(json.dumps({'busy': m.busy(), 'holder': m.holder()}), flush=True)")


class HoldBase(LockBase):
    def env(self, **extra):
        return dict(os.environ, **dict({"PYTHONPATH": str(ROOT), "LC_ALL": "C", "GALIVELOP_LANG": "en"}, **extra))

    def run_hold(self, *args, env=None, timeout=30):
        """`gvrun hold` in its own session, killed by group in the cleanup."""
        argv = [PY, "-m", "gvrun", "hold", *args]
        code, out, err = self.run_session(*argv, env=env, timeout=timeout)
        return subprocess.CompletedProcess(argv, code, out, err)

    def start_hold(self, *args, env=None):
        """`gvrun hold` in its own session (signals from the test come from `kill`, not from a terminal)."""
        proc = subprocess.Popen([PY, "-m", "gvrun", "hold", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, cwd=str(ROOT), env=env or self.env(), start_new_session=True)
        self.addCleanup(self._reap, proc)
        return proc

    @staticmethod
    def _reap(proc):
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        proc.communicate()

    def run_session(self, *argv, env=None, timeout=30):
        """`argv` in its own session, killed by group in the cleanup: (returncode, stdout, stderr)."""
        proc = subprocess.Popen(list(argv), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(ROOT),
                                env=env or self.env(), start_new_session=True)
        self.addCleanup(self._reap, proc)
        out, err = proc.communicate(timeout=timeout)
        return proc.returncode, out, err

    @staticmethod
    def read_line(stream, timeout=10.0):
        """A line of `stream`, or the test fails after `timeout` s (a bare readline() hangs the run on a regression)."""
        line = []
        reader = threading.Thread(target=lambda: line.append(stream.readline()), daemon=True)
        reader.start()
        reader.join(timeout)
        if not line:
            raise AssertionError("no line in %.1f s" % timeout)
        return line[0]

    def orders_in_own_group(self):
        """Orders that `hold.main` starts in this process get their own session and are killed by group in the
        cleanup (REVIEW.md), as those started through `start_hold`."""
        real = subprocess.Popen

        def popen(*args, **kwargs):
            kwargs.setdefault("start_new_session", True)
            proc = real(*args, **kwargs)
            self.addCleanup(self._kill_group, proc.pid)
            return proc

        patch = mock.patch.object(hold.subprocess, "Popen", popen)
        patch.start()
        self.addCleanup(patch.stop)

    @staticmethod
    def _kill_group(pgid):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass

    def wait_for(self, predicate, timeout=10.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.02)
        self.fail("condition not met in %.1f s" % timeout)

    def marker(self, name="ran"):
        return self.tmp / name


class ExitCodeTests(HoldBase):
    """Invariant 18: the code of the order, never one of gvrun's."""

    def test_zero_and_three_pass_through(self):
        self.assertEqual(self.run_hold("gpu", "--", PY, "-c", "pass").returncode, 0)
        self.assertEqual(self.run_hold("gpu", "--", PY, "-c", "raise SystemExit(3)").returncode, 3)

    def test_an_order_killed_by_a_signal_gives_128_plus_n(self):
        # As a command, gvrun hold dies by the same signal (the shell shows 128+N and knows it was a signal).
        res = self.run_hold("gpu", "--", PY, "-c", "import os, signal; os.kill(os.getpid(), signal.SIGTERM)")
        self.assertEqual(res.returncode, -signal.SIGTERM, res.stderr)
        self.assertIs(machine_lock.busy(), False)

    def test_the_output_of_the_order_is_its_own(self):
        res = self.run_hold("gpu", "--", PY, "-c", "import sys; print('out'); print('err', file=sys.stderr)")
        self.assertEqual(res.stdout, "out\n")
        self.assertEqual(res.stderr, "err\n")

    def test_options_after_the_separator_belong_to_the_order(self):
        res = self.run_hold("gpu", "--", PY, "-c", "import sys; print(sys.argv[1:])", "--timeout", "x")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(res.stdout, "['--timeout', 'x']\n")


class LockTests(HoldBase):
    def test_the_order_holds_gpu_with_the_app_in_the_record(self):
        res = self.run_hold("gpu", "--app", "wmf", "--", PY, "-c", SHOW_LOCK)
        self.assertEqual(res.returncode, 0, res.stderr)
        seen = json.loads(res.stdout)
        self.assertIs(seen["busy"], True)
        self.assertEqual(seen["holder"]["app"], "wmf")
        self.assertEqual(seen["holder"]["schema"], "gvrun.lock/1")
        self.assertIsNone(seen["holder"]["entry"])

    def test_after_the_order_gpu_is_free_and_the_record_empty(self):
        self.run_hold("gpu", "--app", "wmf", "--", PY, "-c", "pass")
        self.assertIs(machine_lock.busy(), False)
        self.assertEqual(paths.machine_lock_path().read_bytes(), b"")

    def test_killing_gvrun_hold_leaves_gpu_with_the_order(self):
        # Invariant 3: the order inherited the descriptor, so the lock outlives a `kill -9` of gvrun hold.
        proc = self.start_hold("gpu", "--", PY, "-c",
                               "import time; open(%r, 'w').close(); time.sleep(60)" % str(self.marker()))
        self.wait_for(self.marker().exists)
        os.kill(proc.pid, signal.SIGKILL)
        proc.wait(timeout=10)
        time.sleep(0.1)
        self.assertIs(machine_lock.busy(), True)
        os.killpg(proc.pid, signal.SIGKILL)  # the order, left in the session of gvrun hold
        self.wait_for(lambda: machine_lock.busy() is False)


class WaitTests(HoldBase):
    def test_a_timeout_gives_75_without_running_the_order(self):
        with machine_lock.hold(app="other"):
            res = self.run_hold("gpu", "--timeout", "0.3", "--", PY, "-c",
                                "open(%r, 'w').close()" % str(self.marker()))
        self.assertEqual(res.returncode, hold.EXIT_TIMEOUT)
        self.assertEqual(hold.EXIT_TIMEOUT, 75)
        self.assertFalse(self.marker().exists())
        self.assertIn("0.3", res.stderr)
        self.assertIn("not run", res.stderr)

    def test_the_timeout_takes_a_decimal_point_in_a_comma_locale(self):
        # The locale's conventions are faked (no comma locale needs to be installed): reading the value with them
        # (locale.atof) would take "." as the thousands separator and give 2.0.
        comma = {"decimal_point": ",", "thousands_sep": "."}
        with mock.patch.object(locale, "_override_localeconv", comma):
            self.assertEqual(locale.atof("0.2"), 2.0)  # the fake is in force
            args, _ = hold._parse(["gpu", "--timeout", "0.2", "--", "true"], "en")
        self.assertEqual(args.timeout, 0.2)

    def test_timeout_zero_tries_once(self):
        with machine_lock.hold(app="other"):
            start = time.monotonic()
            res = self.run_hold("gpu", "--timeout", "0", "--", "true")
        self.assertEqual(res.returncode, 75, res.stderr)
        self.assertLess(time.monotonic() - start, 5.0)
        self.assertEqual(self.run_hold("gpu", "--timeout", "0", "--", "true").returncode, 0)

    def test_the_wait_names_the_holder_and_then_runs(self):
        with machine_lock.hold(app="other"):
            proc = self.start_hold("gpu", "--", PY, "-c", "print('ran')")
            line = self.read_line(proc.stderr)
            self.assertIn("other", line)
            self.assertIn(str(os.getpid()), line)
        out, _ = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(out, "ran\n")

    def test_a_signal_while_waiting_cancels_without_running(self):
        with machine_lock.hold(app="other"):
            proc = self.start_hold("gpu", "--", PY, "-c", "open(%r, 'w').close()" % str(self.marker()))
            self.read_line(proc.stderr)  # it is waiting
            os.kill(proc.pid, signal.SIGTERM)
            _, err = proc.communicate(timeout=10)
            self.assertEqual(proc.returncode, -signal.SIGTERM, err)
            self.assertIn("cancelled by SIGTERM", err)
            self.assertIn("not run", err)
            self.assertEqual(machine_lock.holder()["app"], "other")  # it took nothing
        self.assertFalse(self.marker().exists())


class SignalTests(HoldBase):
    def test_sigterm_is_forwarded_and_gvrun_returns_the_code_of_the_order(self):
        code = ("import signal, sys, time\n"
                "signal.signal(signal.SIGTERM, lambda *a: (open(%r, 'w').close(), sys.exit(7)))\n"
                "open(%r, 'w').close()\n"
                "time.sleep(30)\n" % (str(self.marker("term")), str(self.marker())))
        proc = self.start_hold("gpu", "--", PY, "-c", code)
        self.wait_for(self.marker().exists)
        os.kill(proc.pid, signal.SIGTERM)
        proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 7)
        self.assertTrue(self.marker("term").exists())

    def test_the_order_starts_with_the_mask_gvrun_hold_started_with(self):
        # gvrun hold blocks the signals it forwards; the order gets the mask from before (here SIGUSR1 only).
        show = "import signal; print(sorted(int(s) for s in signal.pthread_sigmask(0, [])))"
        start = ("import os, signal, sys; signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGUSR1]); "
                 "os.execv(sys.executable, [sys.executable, '-m', 'gvrun', 'hold', 'gpu', '--', sys.executable, '-c', %r])"
                 % show)
        _, out, err = self.run_session(PY, "-c", start)
        self.assertEqual(out, "[%d]\n" % signal.SIGUSR1, err)


class UsageTests(HoldBase):
    def assertGvrunFailure(self, res, text):
        self.assertEqual(res.returncode, hold.EXIT_GVRUN, res.stderr)
        self.assertEqual(hold.EXIT_GVRUN, 125)
        self.assertIn(text, res.stderr)

    def test_an_unknown_resource_is_125(self):
        res = self.run_hold("nope", "--", "true")
        self.assertGvrunFailure(res, 'unknown resource "nope"')
        self.assertIn("known: gpu, cpu", res.stderr)

    def test_no_order_is_125(self):
        self.assertGvrunFailure(self.run_hold("gpu"), "--")
        self.assertGvrunFailure(self.run_hold("gpu", "--"), "--")

    def test_a_bad_timeout_is_125(self):
        for value in ("-1", "abc", "nan", "inf", "0,5"):
            with self.subTest(value=value):
                self.assertGvrunFailure(self.run_hold("gpu", "--timeout", value, "--", "true"), value)

    def test_a_bad_option_is_125(self):
        self.assertGvrunFailure(self.run_hold("gpu", "--nope", "--", "true"), "--nope")

    def test_an_order_that_is_not_found_is_127(self):
        res = self.run_hold("gpu", "--", str(self.tmp / "missing"))
        self.assertEqual(res.returncode, 127)
        self.assertIn("missing", res.stderr)
        self.assertIs(machine_lock.busy(), False)

    def test_an_order_that_cannot_run_is_126(self):
        script = self.tmp / "noexec.sh"
        script.write_text("#!/bin/sh\nexit 0\n")
        script.chmod(stat.S_IRUSR | stat.S_IWUSR)
        res = self.run_hold("gpu", "--", str(script))
        self.assertEqual(res.returncode, 126)
        self.assertIn("noexec.sh", res.stderr)

    def test_the_lock_cannot_be_opened_is_125(self):
        state = self.tmp / "state"
        state.write_text("not a folder")
        res = self.run_hold("gpu", "--", "true")
        self.assertEqual(res.returncode, 125)
        self.assertIn("gpu.lock", res.stderr)

    def test_help_is_0_on_stdout(self):
        res = self.run_hold("--help")
        self.assertEqual(res.returncode, 0)
        self.assertIn("gvrun hold <resource>[,<resource>...]", res.stdout)
        self.assertIn("gvrun hold gpu", res.stdout)

    def test_spanish_messages(self):
        res = self.run_hold("nope", "--", "true", env=self.env(GALIVELOP_LANG="es"))
        self.assertIn("recurso desconocido «nope»", res.stderr)


class EvictTests(HoldBase):
    """--evict-ollama, run in this process so the wait for Ollama can be short."""

    def setUp(self):
        super().setUp()
        self.orders_in_own_group()

    def main(self, *argv):
        old = signal.pthread_sigmask(signal.SIG_BLOCK, [])
        try:
            return hold.main(list(argv))
        finally:
            self.assertEqual(signal.pthread_sigmask(signal.SIG_SETMASK, old), old)  # mask restored

    def fake(self, **kwargs):
        fake = FakeOllama(models=[{"name": "llama3", "size": 100}], **kwargs).__enter__()
        self.addCleanup(fake.__exit__, None, None, None)
        env = mock.patch.dict(os.environ, {"GVRUN_OLLAMA_URL": fake.url, "GALIVELOP_LANG": "en"})
        env.start()
        self.addCleanup(env.stop)
        return fake

    def test_models_are_unloaded_before_the_order(self):
        fake = self.fake()
        self.addCleanup(mock.patch.stopall)
        mock.patch("sys.stderr").start()  # the "unloaded" line
        code = ("import sys, urllib.request as u; o = u.build_opener(u.ProxyHandler({})); "
                "sys.exit(0 if b'llama3' not in o.open(%r).read() else 4)")
        self.assertEqual(self.main("gpu", "--evict-ollama", "--", PY, "-c",
                                   code % (os.environ["GVRUN_OLLAMA_URL"] + "/api/ps")), 0)
        self.assertTrue(any(body and body.get("keep_alive") == 0 for _, _, body in fake.requests))

    def test_models_that_stay_give_125_without_running(self):
        self.fake(unloads=False)
        with mock.patch.object(hold, "EVICT_WAIT_S", 0.3), mock.patch("sys.stderr") as err:
            code = self.main("gpu", "--evict-ollama", "--", PY, "-c", "open(%r, 'w').close()" % str(self.marker()))
        self.assertEqual(code, 125)
        self.assertIn("llama3", "".join(c.args[0] for c in err.write.call_args_list))
        self.assertFalse(self.marker().exists())
        self.assertIs(machine_lock.busy(), False)

    def test_ollama_off_is_nothing_to_unload(self):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()  # nothing listens there now
        with mock.patch.dict(os.environ, {"GVRUN_OLLAMA_URL": "http://127.0.0.1:%d" % port}):
            self.assertEqual(self.main("gpu", "--evict-ollama", "--", "true"), 0)

    def test_with_gpu_anywhere_in_the_list_it_unloads(self):
        fake = self.fake()
        with mock.patch("sys.stderr"):
            self.assertEqual(self.main("cpu,gpu", "--evict-ollama", "--", "true"), 0)
        self.assertTrue(any(body and body.get("keep_alive") == 0 for _, _, body in fake.requests))

    def test_without_the_option_ollama_is_not_touched(self):
        fake = self.fake()
        self.assertEqual(self.main("gpu", "--", "true"), 0)
        self.assertEqual(fake.requests, [])


class InProcess(HoldBase):
    """`hold.main` called from Python: 128+N instead of dying, and the mask and SIGCHLD of the caller restored."""

    def setUp(self):
        super().setUp()
        self.orders_in_own_group()
        env = mock.patch.dict(os.environ, {"GALIVELOP_LANG": "en"})
        env.start()
        self.addCleanup(env.stop)
        self.err = io.StringIO()
        err = mock.patch("sys.stderr", self.err)
        err.start()
        self.addCleanup(err.stop)

    def main(self, *argv):
        old = signal.pthread_sigmask(signal.SIG_BLOCK, [])
        try:
            return hold.main(list(argv))
        finally:
            self.assertEqual(signal.pthread_sigmask(signal.SIG_SETMASK, old), old)  # mask restored

    def catch(self, sig):
        """A handler for `sig` while the test runs, so a regression delivers it here instead of killing the run."""
        got = []
        old = signal.signal(sig, lambda signo, frame: got.append(signo))
        self.addCleanup(signal.signal, sig, old)
        return got

    def to_me(self, sig):
        signal.pthread_kill(threading.get_ident(), sig)

    def order(self):
        return (PY, "-c", "open(%r, 'w').close()" % str(self.marker()))


class DescriptorTests(HoldBase):
    def test_the_order_keeps_the_descriptors_gvrun_hold_inherited(self):
        # Revisión, punto 2: pass_fds forced close_fds, so `3>file`, `<(...)`, a make jobserver were lost.
        out_file = self.tmp / "fd9"  # not 3: os.open may give 3, and dup2 onto itself keeps it non-inheritable
        start = ("import os, sys; fd = os.open(%r, os.O_WRONLY | os.O_CREAT, 0o600); os.dup2(fd, 9); "
                 "os.execv(sys.executable, [sys.executable, '-m', 'gvrun', 'hold', 'gpu', '--', sys.executable, "
                 "'-c', 'import os; os.write(9, b\"via fd 9\")'])" % str(out_file))
        code, _, err = self.run_session(PY, "-c", start)
        self.assertEqual(code, 0, err)
        self.assertEqual(out_file.read_text(), "via fd 9")


class CallerDescriptorTests(InProcess):
    def test_the_callers_lock_descriptor_is_not_left_inheritable(self):
        # Revisión de la tanda B, 2: machine_lock.hold is reentrant; set_inheritable(True) for the order must not
        # leave the caller's descriptor inheritable for every later os.system or exec.
        with machine_lock.hold(app="caller"):
            fds = machine_lock.held_fds()
            self.assertTrue(fds)
            self.assertEqual(self.main("gpu", "--", "true"), 0, self.err.getvalue())
            self.assertEqual([os.get_inheritable(fd) for fd in fds], [False] * len(fds))


class SigchldTests(HoldBase):
    def test_an_inherited_ignored_sigchld_does_not_eat_the_code(self):
        # With SIGCHLD ignored the kernel reaps the order and Popen.poll() sees ECHILD (it gave 0).
        start = ("import os, signal, sys; signal.signal(signal.SIGCHLD, signal.SIG_IGN); "
                 "os.execv(sys.executable, [sys.executable, '-m', 'gvrun', 'hold', 'gpu', '--', sys.executable, "
                 "'-c', 'raise SystemExit(3)'])")
        code, _, err = self.run_session(PY, "-c", start)
        self.assertEqual(code, 3, err)

    def test_in_process_the_ignored_sigchld_of_the_caller_is_restored(self):
        self.orders_in_own_group()
        old = signal.signal(signal.SIGCHLD, signal.SIG_IGN)
        self.addCleanup(signal.signal, signal.SIGCHLD, old)
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(hold.main(["gpu", "--", PY, "-c", "raise SystemExit(3)"]), 3)
        self.assertEqual(signal.getsignal(signal.SIGCHLD), signal.SIG_IGN)


class DieBySignalTests(HoldBase):
    """As a command, a signal that killed the order or cancelled the wait kills gvrun hold too (as GNU timeout)."""

    def test_ctrl_c_stops_a_bash_loop(self):
        # Ctrl-C as the terminal does it: SIGINT to the whole group. bash stops the loop only if its child died by
        # SIGINT; with gvrun hold exiting 130 it took the signal as handled by the order and went on.
        order = ("import os, sys, time\n"
                 "if os.path.exists(%r): sys.exit(0)\n"
                 "open(%r, 'w').close()\n"
                 "time.sleep(30)\n" % (str(self.marker()), str(self.marker())))
        proc = subprocess.Popen(["bash", "-c", 'for i in 1 2; do "$@"; done; echo looped', "_", PY, "-m", "gvrun",
                                 "hold", "gpu", "--", PY, "-c", order], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, cwd=str(ROOT), env=self.env(),
                                start_new_session=True)
        self.addCleanup(self._reap, proc)
        self.wait_for(self.marker().exists)
        os.killpg(proc.pid, signal.SIGINT)
        out, err = proc.communicate(timeout=20)
        self.assertEqual(out, "", err)
        self.assertEqual(proc.returncode, -signal.SIGINT, err)

    def test_an_order_killed_by_sigint_sigquit_or_sighup_kills_gvrun_hold_by_it(self):
        for sig in (signal.SIGINT, signal.SIGQUIT, signal.SIGHUP):
            with self.subTest(sig=sig.name):
                code, _, err = self.run_session(PY, "-m", "gvrun", "hold", "gpu", "--", PY, "-c",
                                                "import os, resource, signal; signal.signal(%d, signal.SIG_DFL); "
                                                "resource.setrlimit(resource.RLIMIT_CORE, (0, 0)); "
                                                "os.kill(os.getpid(), %d)" % (sig, sig))
                self.assertEqual(code, -sig, err)
                self.assertNotIn("Traceback", err)
                self.assertIs(machine_lock.busy(), False)

    def test_an_order_killed_by_another_signal_gives_128_plus_n_without_dying(self):
        code, _, err = self.run_session(PY, "-m", "gvrun", "hold", "gpu", "--", PY, "-c",
                                        "import os, signal; os.kill(os.getpid(), signal.SIGUSR1)")
        self.assertEqual(code, 128 + signal.SIGUSR1, err)

    def test_an_order_that_exits_with_130_is_not_a_signal(self):
        code, _, err = self.run_session(PY, "-m", "gvrun", "hold", "gpu", "--", PY, "-c", "raise SystemExit(130)")
        self.assertEqual(code, 130, err)


class InProcessSignalTests(InProcess):
    def test_an_order_killed_by_sigterm_gives_143(self):
        code = self.main("gpu", "--", PY, "-c", "import os, signal; os.kill(os.getpid(), signal.SIGTERM)")
        self.assertEqual(code, 128 + signal.SIGTERM)
        self.assertIs(machine_lock.busy(), False)

    def test_a_signal_before_taking_the_lock_cancels_without_running(self):
        got = self.catch(signal.SIGTERM)
        old = signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM])
        self.addCleanup(signal.pthread_sigmask, signal.SIG_SETMASK, old)
        self.to_me(signal.SIGTERM)  # pending before gvrun hold blocks anything
        self.assertEqual(self.main("gpu", "--", *self.order()), 128 + signal.SIGTERM)
        self.assertIn("cancelled by SIGTERM", self.err.getvalue())
        self.assertFalse(self.marker().exists())
        self.assertIs(machine_lock.busy(), False)
        self.assertEqual(got, [])

    def other_holds(self, app="other"):
        """Another thread of this process holds the lock (a new descriptor: it conflicts) until the cleanup."""
        taken, done = threading.Event(), threading.Event()

        def other():
            with machine_lock.hold(app=app):
                taken.set()
                done.wait(30)

        thread = threading.Thread(target=other)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(done.set)
        self.assertTrue(taken.wait(10))

    def say_then(self, when, sig):
        """`hold._say` that sends `sig` to this thread right after writing the message `when`."""
        real_say = hold._say

        def say(key, lang, **params):
            real_say(key, lang, **params)
            if key == when:
                self.to_me(sig)

        return mock.patch.object(hold, "_say", say)

    def test_a_signal_while_writing_the_timeout_is_not_lost(self):
        # Revisión A, hallazgo 1: the early exits (75, 125) looked at no late signal; it was dropped and gvrun hold
        # gave 75 instead of ending by it.
        got = self.catch(signal.SIGTERM)
        self.other_holds()
        with self.say_then("hold.timeout", signal.SIGTERM):
            self.assertEqual(self.main("gpu", "--timeout", "0", "--", *self.order()), 128 + signal.SIGTERM)
        self.assertIn("still busy", self.err.getvalue())
        self.assertFalse(self.marker().exists())
        self.assertEqual(got, [])

    def test_a_signal_while_writing_a_gvrun_failure_is_not_lost(self):
        got = self.catch(signal.SIGINT)
        failure = OSError(errno.ENOLCK, os.strerror(errno.ENOLCK))
        with self.say_then("hold.failed", signal.SIGINT), \
                mock.patch.object(machine_lock.fcntl, "flock", side_effect=failure):
            self.assertEqual(self.main("gpu", "--", *self.order()), 128 + signal.SIGINT)
        self.assertEqual(got, [])

    def test_a_holder_without_app_is_named_by_its_pid(self):
        self.other_holds(app=None)
        self.assertEqual(self.main("gpu", "--timeout", "0.2", "--", *self.order()), hold.EXIT_TIMEOUT)
        self.assertIn("held by pid %d, without an application name" % os.getpid(), self.err.getvalue())
        self.assertNotIn("None", self.err.getvalue())

    def test_a_signal_while_waiting_gives_128_plus_n(self):
        got = self.catch(signal.SIGINT)
        taken, done = threading.Event(), threading.Event()

        def other():
            with machine_lock.hold(app="other"):
                taken.set()
                done.wait(30)

        thread = threading.Thread(target=other)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(done.set)
        self.assertTrue(taken.wait(10))
        real_say = hold._say

        def say(key, lang, **params):  # the signal arrives once it is waiting
            real_say(key, lang, **params)
            if key == "hold.waiting":
                self.to_me(signal.SIGINT)

        with mock.patch.object(hold, "_say", say):
            self.assertEqual(self.main("gpu", "--", *self.order()), 128 + signal.SIGINT)
        self.assertIn("cancelled by SIGINT", self.err.getvalue())
        self.assertFalse(self.marker().exists())
        self.assertEqual(got, [])

    def test_a_signal_after_the_last_sigtimedwait_is_not_left_pending(self):
        # It arrives once the order has exited: before the fix it was delivered on restoring the mask (death by
        # SIGTERM, KeyboardInterrupt) and the code was the order's.
        for sig in (signal.SIGTERM, signal.SIGINT):
            with self.subTest(sig=sig.name):
                got = self.catch(sig)
                real_run = hold._run

                def run(*args, sig=sig):
                    result = real_run(*args)
                    self.to_me(sig)
                    return result

                with mock.patch.object(hold, "_run", run):
                    self.assertEqual(self.main("gpu", "--", PY, "-c", "pass"), 128 + sig)
                self.assertEqual(got, [])
                self.assertEqual(signal.sigpending() & {sig}, set())
                self.assertIs(machine_lock.busy(), False)


class SignalWindowTests(InProcess):
    """R13.3: signals forced into the windows around the order. A test cannot make the kernel's terminal signals, so
    `terminal` has gvrun hold take the ones of `to_me` for them."""

    def terminal(self):
        old = signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGUSR1])
        try:
            self.to_me(signal.SIGUSR1)
            code = signal.sigtimedwait([signal.SIGUSR1], 0).si_code
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, old)
        patch = mock.patch.object(hold, "SI_KERNEL", code)
        patch.start()
        self.addCleanup(patch.stop)

    def after_the_run(self, sig):
        real_run = hold._run

        def run(*args):
            result = real_run(*args)
            self.to_me(sig)
            return result

        return mock.patch.object(hold, "_run", run)

    def as_the_order_exits(self, sig):
        """`sig` is pending when `Popen.poll` first gives the code of the order."""
        real = hold.subprocess.Popen

        def popen(*args, **kwargs):
            proc = real(*args, **kwargs)
            poll, sent = proc.poll, []

            def polled():
                code = poll()
                if code is not None and not sent:
                    sent.append(sig)
                    self.to_me(sig)
                return code

            proc.poll = polled
            return proc

        return mock.patch.object(hold.subprocess, "Popen", popen)

    def test_a_signal_just_before_the_fork_runs_nothing(self):
        got = self.catch(signal.SIGINT)
        real = slots.thread_fds

        def thread_fds():  # the last thing before the order is started
            self.to_me(signal.SIGINT)
            return real()

        with mock.patch.object(slots, "thread_fds", thread_fds):
            self.assertEqual(self.main("gpu", "--", *self.order()), 128 + signal.SIGINT)
        self.assertIn("cancelled by SIGINT", self.err.getvalue())
        self.assertFalse(self.marker().exists())
        self.assertIs(machine_lock.busy(), False)
        self.assertEqual(got, [])

    def test_a_terminal_signal_after_the_order_ended_is_not_dropped(self):
        got = self.catch(signal.SIGINT)
        self.terminal()
        with self.after_the_run(signal.SIGINT):
            self.assertEqual(self.main("gpu", "--", "true"), 128 + signal.SIGINT)
        self.assertEqual(got, [])

    def test_a_terminal_signal_pending_as_the_order_exits_reached_it(self):
        got = self.catch(signal.SIGINT)
        self.terminal()
        with self.as_the_order_exits(signal.SIGINT):
            self.assertEqual(self.main("gpu", "--", "true"), 0)
        self.assertEqual(got, [])

    def test_a_sent_signal_pending_as_the_order_exits_is_not_lost(self):
        got = self.catch(signal.SIGTERM)
        with self.as_the_order_exits(signal.SIGTERM):
            self.assertEqual(self.main("gpu", "--", "true"), 128 + signal.SIGTERM)
        self.assertEqual(got, [])

    def test_an_ignored_terminal_signal_after_the_order_stays_ignored(self):
        old = signal.signal(signal.SIGHUP, signal.SIG_IGN)  # as under nohup
        self.addCleanup(signal.signal, signal.SIGHUP, old)
        self.terminal()
        with self.after_the_run(signal.SIGHUP):
            self.assertEqual(self.main("gpu", "--", "true"), 0)


class GroupSignalTests(HoldBase):
    def test_a_signal_to_the_group_is_also_forwarded_to_the_order(self):
        # Q-55 (c), the current behaviour: a signal sent to the group (SI_USER) reaches the order directly, as a
        # member of the group, and gvrun hold forwards it again, so the order gets it twice. Two standard signals can
        # merge while the first is pending, so the forwarded copy is seen alone: the order leaves the group
        # (os.setsid) and must still get SIGTERM, sent by gvrun hold.
        code = ("import os, signal\n"
                "os.setsid()\n"
                "signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM])\n"
                "open(%r, 'w').write(str(os.getpid()))\n"
                "info = signal.sigtimedwait([signal.SIGTERM], 10)\n"
                "print(info and info.si_pid, flush=True)\n" % str(self.marker()))
        proc = self.start_hold("gpu", "--", PY, "-c", code)
        self.wait_for(lambda: self.marker().exists() and self.marker().read_text())
        order = int(self.marker().read_text())
        self.addCleanup(self._kill_order, order)
        os.killpg(proc.pid, signal.SIGTERM)  # the order is no longer in this group
        out, err = proc.communicate(timeout=20)
        self.assertEqual(out, "%d\n" % proc.pid, err)  # forwarded by gvrun hold
        self.assertEqual(proc.returncode, 0, err)

    @staticmethod
    def _kill_order(pid):
        try:
            os.killpg(pid, signal.SIGKILL)  # the order leads its own session
        except (ProcessLookupError, PermissionError):
            pass


class PlatformTests(InProcess):
    def test_without_sigtimedwait_it_is_125_with_a_message(self):
        real = signal.sigtimedwait
        del signal.sigtimedwait
        self.addCleanup(setattr, signal, "sigtimedwait", real)
        self.assertEqual(self.main("gpu", "--", *self.order()), hold.EXIT_GVRUN)
        self.assertIn("has no signal.sigtimedwait", self.err.getvalue())
        self.assertNotIn("Traceback", self.err.getvalue())
        self.assertFalse(self.marker().exists())

    def test_a_flock_failure_that_is_not_busy_is_125_with_a_message(self):
        failure = OSError(errno.ENOLCK, os.strerror(errno.ENOLCK))
        with mock.patch.object(machine_lock.fcntl, "flock", side_effect=failure):
            self.assertEqual(self.main("gpu", "--", *self.order()), hold.EXIT_GVRUN)
        self.assertIn("cannot lock the machine lock", self.err.getvalue())
        self.assertIn(os.strerror(errno.ENOLCK), self.err.getvalue())
        self.assertIn("gpu.lock", self.err.getvalue())
        self.assertFalse(self.marker().exists())


REAL_POPEN = subprocess.Popen  # before `orders_in_own_group` replaces it


class ErrorPathTests(InProcess):
    """R15.2: holders nobody can name and system calls that fail. Invariants that already held."""

    def test_a_timeout_that_float_cannot_read_is_125_with_the_value(self):
        """Invariant that already held: only digits and signs, yet not a number."""
        for value in ("1.2.3", "e", "+-1"):
            with self.subTest(value=value):
                self.assertEqual(self.main("gpu", "--timeout", value, "--", *self.order()), hold.EXIT_GVRUN)
                self.assertIn(hold.i18n.t("error.hold.bad_timeout", "en", value=value), self.err.getvalue())
        self.assertFalse(self.marker().exists())

    def test_a_holder_without_a_record_is_named_as_unknown(self):
        """Invariant that already held: a gpu taken by a process that wrote nothing is not named "None"."""
        self.holder()
        self.assertEqual(self.main("gpu", "--timeout", "0.2", "--", *self.order()), hold.EXIT_TIMEOUT)
        self.assertIn(hold.i18n.t("hold.holder_unknown", "en"), self.err.getvalue())
        self.assertNotIn("None", self.err.getvalue())
        self.assertFalse(self.marker().exists())

    def test_a_signal_that_cannot_be_forwarded_keeps_the_code_of_the_order(self):
        """Invariant that already held (18): `send_signal` failing does not turn into a failure of gvrun."""
        self.catch(signal.SIGTERM)
        started, go = self.marker("started"), self.marker("go")
        me, done, tried = threading.get_ident(), threading.Event(), []

        def send_signal(proc, sig):
            tried.append(sig)
            go.touch()
            raise PermissionError(errno.EPERM, os.strerror(errno.EPERM))

        def sender():
            while not started.exists():
                if done.wait(0.01):
                    return
            signal.pthread_kill(me, signal.SIGTERM)

        thread = threading.Thread(target=sender)
        order = ("import os, time; open(%r, 'w').close()\n"
                 "end = time.monotonic() + 30\n"
                 "while not os.path.exists(%r) and time.monotonic() < end: time.sleep(0.01)\n"
                 "raise SystemExit(3)") % (str(started), str(go))
        with mock.patch.object(REAL_POPEN, "send_signal", send_signal):
            thread.start()
            try:
                code = self.main("gpu", "--", PY, "-c", order)
            finally:
                done.set()
                thread.join(10)
        self.assertEqual(code, 3, self.err.getvalue())
        self.assertEqual(tried, [signal.SIGTERM])
        self.assertIs(machine_lock.busy(), False)

    def test_an_oserror_while_taking_is_125_with_the_lock_message(self):
        """Invariant that already held. `slots.hold` turns a failed flock into ``slots.lock_failed``, so this last
        net is only reached by an OSError it did not wrap: `slots.hold` is faked."""
        failure = OSError(errno.ENOLCK, os.strerror(errno.ENOLCK))
        with mock.patch.object(slots, "hold", side_effect=failure):
            self.assertEqual(self.main("gpu", "--", *self.order()), hold.EXIT_GVRUN)
        self.assertIn("cannot lock the machine lock", self.err.getvalue())
        self.assertIn(os.strerror(errno.ENOLCK), self.err.getvalue())
        self.assertFalse(self.marker().exists())

    def test_an_oserror_once_taken_is_not_reported_as_a_lock_failure(self):
        """Invariant that already held: after taking, an OSError goes up as is and gpu is released."""
        with mock.patch.object(hold.ollama, "evict", side_effect=OSError(errno.EIO, "boom")):
            with self.assertRaises(OSError) as cm:
                self.main("gpu", "--evict-ollama", "--", *self.order())
        self.assertEqual(cm.exception.errno, errno.EIO)
        self.assertNotIn("cannot lock", self.err.getvalue())
        self.assertFalse(self.marker().exists())
        self.assertIs(machine_lock.busy(), False)


class RegistryTests(HoldBase):  # R12.3: gvrun hold --app registers itself as `hold`, without a port
    SHOW = ("import json; from gvrun import registry; "
            "print(json.dumps([r['record'] for r in registry.records()]), flush=True)")

    def test_with_app_the_order_sees_the_hold_record_and_it_goes_after(self):
        res = self.run_hold("gpu", "--app", "gimg", "--", PY, "-c", self.SHOW)
        self.assertEqual(res.returncode, 0, res.stderr)
        [record] = json.loads(res.stdout)
        self.assertEqual((record["app"], record["roles"], record["port"], record["data"]),
                         ("gimg", ["hold"], None, None))
        self.assertEqual(sorted((paths.state_dir() / "apps").iterdir()), [])

    def test_without_app_nothing_is_registered(self):
        res = self.run_hold("gpu", "--", PY, "-c", self.SHOW)
        self.assertEqual((res.returncode, res.stdout), (0, "[]\n"), res.stderr)

    def test_a_registry_that_cannot_be_written_keeps_the_code_of_the_order(self):
        paths.state_dir().mkdir(parents=True)
        (paths.state_dir() / "apps").write_text("not a folder", encoding="utf-8")
        res = self.run_hold("gpu", "--app", "gimg", "--", PY, "-c", "raise SystemExit(3)")
        self.assertEqual((res.returncode, res.stderr), (3, ""))


# -- R12.4: several resources (docs/tasks/R12.4.md, point 4) -------------------------------------------------------
# Edge cases of processes and signals, one test each: the timeout expires waiting for the second resource (the first
# is released); one budget for all of them; a signal while waiting for the second; a signal between two takings (both
# free); a signal while releasing; gvrun hold killed with SIGKILL (the order keeps every slot, invariant 3); a thread
# that already holds a later resource (machine.bad_order).

# The order prints whether gpu and the slots of cpu and red are busy, seen from new descriptors.
SHOW_SLOTS = ("import json; from gvrun import slots; "
              "print(json.dumps({r: [slots.busy(r, i) for i in range(n)] "
              "for r, n in (('gpu', 1), ('cpu', 2), ('red', 2))}), flush=True)")


class ResourcesMixin:
    def resources(self, text='{"schema": "gvrun.resources/0", "capacity": {"cpu": 2, "red": 2}}'):
        paths.state_dir().mkdir(parents=True, exist_ok=True)
        paths.resources_path().write_text(text, encoding="utf-8")

    def nothing_held(self):
        self.assertIs(machine_lock.busy(), False)
        for resource, capacity in slots.known():
            for index in range(capacity if resource != "gpu" else 0):
                self.assertIs(slots.busy(resource, index), False, "%s %d" % (resource, index))


class ListTests(ResourcesMixin, HoldBase):
    def test_every_known_resource_is_accepted_and_held_by_the_order(self):
        self.resources()
        res = self.run_hold("gpu,cpu,red", "--app", "a", "--", PY, "-c", SHOW_SLOTS)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout), {"gpu": [True], "cpu": [True, False], "red": [True, False]})
        for name in ("cpu", "red"):
            with self.subTest(name=name):
                self.assertEqual(self.run_hold(name, "--", "true").returncode, 0)
        self.nothing_held()

    def test_the_order_of_the_call_does_not_matter(self):
        self.resources()
        res = self.run_hold("red,cpu,gpu", "--", PY, "-c", SHOW_SLOTS)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout), {"gpu": [True], "cpu": [True, False], "red": [True, False]})

    def test_a_repeated_resource_takes_one_slot(self):
        self.resources()
        res = self.run_hold("cpu,red,cpu", "--", PY, "-c", SHOW_SLOTS)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual(json.loads(res.stdout), {"gpu": [False], "cpu": [True, False], "red": [True, False]})

    def test_odd_lists_are_125_without_running(self):
        for given in ("gpu,", ",", "", ",gpu", "gpu,,cpu", " gpu", "gpu, cpu", "gpu,cpu ", "gpu\tcpu"):
            with self.subTest(given=given):
                res = self.run_hold(given, "--", PY, "-c", "open(%r, 'w').close()" % str(self.marker()))
                self.assertEqual(res.returncode, 125, res.stderr)
                self.assertIn("is not a list of resources", res.stderr)
                self.assertFalse(self.marker().exists())

    def test_an_unknown_resource_in_a_list_takes_nothing(self):
        res = self.run_hold("gpu,nope", "--", PY, "-c", "open(%r, 'w').close()" % str(self.marker()))
        self.assertEqual(res.returncode, 125, res.stderr)
        self.assertIn('unknown resource "nope"', res.stderr)
        self.assertFalse(self.marker().exists())
        self.assertFalse(paths.machine_lock_path().exists())  # it did not even open gpu

    def test_a_broken_resources_file_is_125_and_takes_nothing(self):
        self.resources("{")
        res = self.run_hold("gpu", "--", PY, "-c", "open(%r, 'w').close()" % str(self.marker()))
        self.assertEqual(res.returncode, 125, res.stderr)
        self.assertIn("resources.json is not valid (json): nothing is taken", res.stderr)
        self.assertFalse(self.marker().exists())
        self.assertFalse(paths.machine_lock_path().exists())

    def test_evict_ollama_without_gpu_is_125(self):
        self.resources()
        for given in ("cpu", "red,cpu"):
            with self.subTest(given=given):
                res = self.run_hold(given, "--evict-ollama", "--", PY, "-c",
                                    "open(%r, 'w').close()" % str(self.marker()))
                self.assertEqual(res.returncode, 125, res.stderr)
                self.assertIn("--evict-ollama needs gpu", res.stderr)
                self.assertFalse(self.marker().exists())

    def test_killing_gvrun_hold_leaves_every_slot_with_the_order(self):
        # Invariant 3: the order inherited the descriptor of every slot.
        proc = self.start_hold("gpu,cpu", "--", PY, "-c",
                               "import time; open(%r, 'w').close(); time.sleep(60)" % str(self.marker()))
        self.wait_for(self.marker().exists)
        os.kill(proc.pid, signal.SIGKILL)
        proc.wait(timeout=10)
        time.sleep(0.1)
        self.assertEqual((machine_lock.busy(), slots.busy("cpu", 0)), (True, True))
        os.killpg(proc.pid, signal.SIGKILL)  # the order, left in the session of gvrun hold
        self.wait_for(lambda: machine_lock.busy() is False and slots.busy("cpu", 0) is False)

    def test_the_wait_names_the_missing_resource_and_its_holder(self):
        with slots.hold("cpu", app="other"):
            proc = self.start_hold("gpu,cpu", "--", PY, "-c", "print('ran')")
            line = self.read_line(proc.stderr)
            self.assertIn("waiting for cpu (held by other, pid %d)" % os.getpid(), line)
        out, err = proc.communicate(timeout=10)
        self.assertEqual((proc.returncode, out), (0, "ran\n"), err)


class ListInProcessTests(ResourcesMixin, InProcess):
    def holds(self, resource, app="other", release_after=30.0):
        """Another thread holds `resource` (new descriptors: it conflicts) for `release_after` s or until the cleanup."""
        taken, done = threading.Event(), threading.Event()

        def other():
            with slots.hold(resource, app=app):
                taken.set()
                done.wait(release_after)

        thread = threading.Thread(target=other)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(done.set)
        self.assertTrue(taken.wait(10))

    def say_then(self, when, sig):
        """`hold._say` that sends `sig` to this thread right after writing the message `when`."""
        real_say = hold._say

        def say(key, lang, **params):
            real_say(key, lang, **params)
            if key == when:
                self.to_me(sig)

        return mock.patch.object(hold, "_say", say)

    def signal_in_slot(self, sig, when):
        """`slots._hold_slot` that sends `sig` to this thread `when` ("before" taking or "after" releasing)."""
        real = slots._hold_slot

        @contextlib.contextmanager
        def hold_slot(*args, **kwargs):
            if when == "before":
                self.to_me(sig)
            with real(*args, **kwargs) as index:
                yield index
            if when == "after":
                self.to_me(sig)

        return mock.patch.object(slots, "_hold_slot", hold_slot)

    def test_it_takes_them_in_the_fixed_order(self):
        self.resources()
        taken = []
        real = slots._track

        def track(name):
            taken.append(name)
            return real(name)

        with mock.patch.object(slots, "_track", track):
            self.assertEqual(self.main("red,cpu,gpu,cpu", "--", "true"), 0, self.err.getvalue())
        self.assertEqual(taken, ["gpu", "cpu", "red"])
        self.nothing_held()

    def test_a_timeout_on_the_second_releases_the_first(self):
        self.holds("cpu")
        self.assertEqual(self.main("gpu,cpu", "--timeout", "0.2", "--", *self.order()), hold.EXIT_TIMEOUT)
        self.assertIn("cpu still busy after 0.2 s", self.err.getvalue())
        self.assertFalse(self.marker().exists())
        self.assertIs(machine_lock.busy(), False)

    def test_the_timeout_is_one_budget_for_all(self):
        self.holds("gpu", release_after=1.5)
        self.holds("cpu")
        start = time.monotonic()
        self.assertEqual(self.main("gpu,cpu", "--timeout", "2", "--", *self.order()), hold.EXIT_TIMEOUT)
        elapsed = time.monotonic() - start
        self.assertGreater(elapsed, 1.9)
        self.assertLess(elapsed, 3.0)  # a budget per resource would wait 1.5 + 2 s; 1 s of slack for a loaded machine
        self.assertIn("waiting for gpu", self.err.getvalue())
        self.assertIn("cpu still busy after 2 s", self.err.getvalue())
        self.wait_for(lambda: machine_lock.busy() is False)

    def test_a_signal_while_waiting_for_the_second_releases_the_first(self):
        got = self.catch(signal.SIGTERM)
        self.holds("cpu")
        with self.say_then("hold.waiting", signal.SIGTERM):
            self.assertEqual(self.main("gpu,cpu", "--", *self.order()), 128 + signal.SIGTERM)
        self.assertIn("waiting for cpu", self.err.getvalue())
        self.assertIn("cancelled by SIGTERM", self.err.getvalue())
        self.assertFalse(self.marker().exists())
        self.assertIs(machine_lock.busy(), False)
        self.assertEqual(got, [])

    def test_a_signal_between_two_takings_runs_nothing_and_releases_all(self):
        got = self.catch(signal.SIGINT)
        with self.signal_in_slot(signal.SIGINT, "before"):
            self.assertEqual(self.main("gpu,cpu", "--", *self.order()), 128 + signal.SIGINT)
        self.assertIn("cancelled by SIGINT", self.err.getvalue())
        self.assertFalse(self.marker().exists())
        self.nothing_held()
        self.assertEqual(got, [])

    def test_a_signal_while_releasing_is_not_lost(self):
        got = self.catch(signal.SIGTERM)
        with self.signal_in_slot(signal.SIGTERM, "after"):
            self.assertEqual(self.main("gpu,cpu", "--", *self.order()), 128 + signal.SIGTERM)
        self.assertTrue(self.marker().exists())  # the order ran; the signal came after
        self.assertEqual(signal.sigpending() & {signal.SIGTERM}, set())
        self.nothing_held()
        self.assertEqual(got, [])

    def test_a_thread_that_holds_a_later_resource_gets_bad_order(self):
        with slots.hold("cpu"):
            self.assertEqual(self.main("gpu", "--", *self.order()), hold.EXIT_GVRUN)
        self.assertIn('already holds "cpu" and asks for "gpu"', self.err.getvalue())
        self.assertFalse(self.marker().exists())
        self.nothing_held()

    def test_the_order_does_not_inherit_a_slot_of_another_thread(self):
        # Review of tramo B: the order inherited slots.held_fds(), those of the whole process, and kept a slot that
        # another thread had let go (busy, with its record emptied) until the order ended.
        self.resources()
        for other, mine in (("red", "cpu"), ("gpu", "cpu"), ("red", "gpu")):
            with self.subTest(other=other, mine=mine):
                started, released, out = (self.tmp / ("%s-%s-%s" % (other, mine, n)) for n in ("s", "r", "o"))
                path = paths.machine_lock_path() if other == "gpu" else paths.slot_path(other, 0)
                order = ("import fcntl, os, time\n"  # once the other thread let go: is its slot still busy?
                         "open(%r, 'w').close()\n"
                         "while not os.path.exists(%r): time.sleep(0.02)\n"
                         "fd = os.open(%r, os.O_RDONLY)\n"
                         "try:\n    fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB); busy = 'free'\n"
                         "except BlockingIOError:\n    busy = 'busy'\n"
                         "open(%r, 'w').write(busy)\n" % (str(started), str(released), str(path), str(out)))

                def hold_it():
                    with slots.hold(other, app="other"):
                        deadline = time.monotonic() + 30
                        while not started.exists() and time.monotonic() < deadline:
                            time.sleep(0.02)
                    released.touch()

                thread = threading.Thread(target=hold_it)
                thread.start()
                self.addCleanup(thread.join)
                self.addCleanup(released.touch)
                thread_holds = time.monotonic() + 10
                while slots.busy(other, 0) is not True and time.monotonic() < thread_holds:
                    time.sleep(0.02)
                self.assertEqual(self.main(mine, "--", PY, "-c", order), 0, self.err.getvalue())
                thread.join(10)
                self.assertEqual(out.read_text(), "free")
                self.nothing_held()

    def test_a_gpu_flock_failure_keeps_the_message_of_gvrun_hold_gpu(self):
        failure = OSError(errno.ENOLCK, os.strerror(errno.ENOLCK))
        with mock.patch.object(machine_lock.fcntl, "flock", side_effect=failure):
            self.assertEqual(self.main("cpu,gpu", "--", *self.order()), hold.EXIT_GVRUN)
        self.assertIn("cannot lock the machine lock", self.err.getvalue())
        self.assertFalse(self.marker().exists())


if __name__ == "__main__":
    unittest.main()
