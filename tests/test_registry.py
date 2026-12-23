"""R12.3: the registry (`gvrun.app/0`, `gvrun.wait/0`, docs/tasks/R12.3.md, DDD §9.2): one record per process with
its roles merged, dead records of the same application removed on registering, `alive` with the pid's start time,
waits written by `machine_lock.hold` while it waits, and invariant 17 (the registry never decides). Linux only."""
import json
import os
import shutil
import stat
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from gvrun import fsutil, machine_lock, paths, registry
from tests import jsonschema_lite as js
from tests.test_machine_lock import ROOT, LockBase

APP_SCHEMA = json.loads((ROOT / "schemas" / "gvrun.app.0.json").read_text(encoding="utf-8"))
WAIT_SCHEMA = json.loads((ROOT / "schemas" / "gvrun.wait.0.json").read_text(encoding="utf-8"))
SLEEPER = "import time; print('up', flush=True); time.sleep(60)"
# Invariant 17: holds gpu (waiting first, as the others), records when, and prints the span.
HOLD_STAMPS = (
    "import sys, time\n"
    "from gvrun import machine_lock\n"
    "with machine_lock.hold(poll_s=0.01, app='inv17', entry=sys.argv[1]):\n"
    "    t0 = time.monotonic(); time.sleep(0.25); t1 = time.monotonic()\n"
    "print(t0, t1, flush=True)\n")


class RegistryBase(LockBase):
    def app_files(self):
        folder = paths.state_dir() / "apps"
        return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []

    def wait_files(self):
        folder = paths.state_dir() / "waiting"
        return sorted(p.name for p in folder.iterdir()) if folder.is_dir() else []

    def mine(self, app):
        return json.loads((paths.state_dir() / "apps" / ("%s-%d.json" % (app, os.getpid()))).read_text("utf-8"))

    def dead_pid(self):
        """The pid of a process that already ended."""
        proc = subprocess.Popen([sys.executable, "-c", "pass"])
        proc.wait()
        return proc.pid

    def live_pid(self):
        proc = self.spawn(SLEEPER)
        self.assertEqual(proc.stdout.readline().strip(), "up")
        return proc.pid

    def plant(self, app, pid, start):
        record = {"schema": "gvrun.app/0", "app": app, "pid": pid, "pidStart": start, "roles": ["worker"],
                  "port": None, "data": None, "version": "0", "since": "2026-01-01T00:00:00Z"}
        fsutil.write_json(paths.state_dir() / "apps" / ("%s-%d.json" % (app, pid)), record, mode=0o600)


class InterruptedDict(dict):
    """A `registry._active` interrupted right after `setdefault`, before the entry is added."""

    def setdefault(self, key, default=None):
        super().setdefault(key, default)
        raise KeyboardInterrupt


class RegisterTests(RegistryBase):
    def test_register_writes_a_valid_private_record_and_removes_it_on_leaving(self):
        with registry.registered("gimg", "worker", data="/d"):
            self.assertEqual(self.app_files(), ["gimg-%d.json" % os.getpid()])
            record = self.mine("gimg")
            self.assertEqual(js.errors(record, APP_SCHEMA, APP_SCHEMA), [])
            self.assertEqual((record["roles"], record["port"], record["data"]), (["worker"], None, "/d"))
            self.assertEqual(record["pidStart"], registry.pid_start(os.getpid()))
            mode = (paths.state_dir() / "apps" / self.app_files()[0]).stat().st_mode
            self.assertEqual(stat.S_IMODE(mode), 0o600)
        self.assertEqual(self.app_files(), [])

    def test_roles_of_one_process_merge_into_one_record(self):
        with registry.registered("gimg", "worker", data="/d"):
            with registry.registered("gimg", "server", port=8765):
                record = self.mine("gimg")
                self.assertEqual((record["roles"], record["port"], record["data"]), (["server", "worker"], 8765, "/d"))
                self.assertEqual(len(self.app_files()), 1)
            record = self.mine("gimg")
            self.assertEqual((record["roles"], record["port"], record["data"]), (["worker"], None, "/d"))
        self.assertEqual(self.app_files(), [])

    def test_dead_records_of_the_same_app_go_on_registering_and_others_stay(self):
        dead, live = self.dead_pid(), self.live_pid()
        self.plant("gimg", dead, None)
        self.plant("gimg", live, registry.pid_start(live))
        self.plant("gvoice", dead, None)
        with registry.registered("gimg", "hold"):
            self.assertEqual(self.app_files(), sorted(["gimg-%d.json" % live, "gimg-%d.json" % os.getpid(),
                                                       "gvoice-%d.json" % dead]))
        self.assertEqual(self.app_files(), sorted(["gimg-%d.json" % live, "gvoice-%d.json" % dead]))

    def test_a_reused_pid_with_another_start_is_dead_and_cleaned(self):
        live = self.live_pid()
        start = registry.pid_start(live)
        self.assertIsInstance(start, int)
        self.assertTrue(registry.alive(live, start))
        self.assertTrue(registry.alive(live, None))  # without pidStart, kill only
        self.assertFalse(registry.alive(live, start + 1))
        self.assertFalse(registry.alive(self.dead_pid(), None))
        self.plant("gimg", live, start + 1)
        self.assertEqual([r["alive"] for r in registry.records()], [False])
        with registry.registered("gimg", "worker"):
            self.assertEqual(self.app_files(), ["gimg-%d.json" % os.getpid()])

    def test_a_write_that_fails_is_ignored(self):
        state = paths.state_dir()
        state.mkdir(parents=True)
        (state / "apps").write_text("not a folder", encoding="utf-8")
        ran = []
        with registry.registered("gimg", "worker"):
            ran.append(True)
        self.assertEqual(ran, [True])
        with mock.patch.object(registry.fsutil, "write_json", side_effect=OSError(28, "No space left")):
            with registry.registered("gvoice", "worker"):
                ran.append(True)
        self.assertEqual(ran, [True, True])

    def test_the_body_errors_still_propagate_and_the_record_goes(self):
        with self.assertRaisesRegex(RuntimeError, "boom"):
            with registry.registered("gimg", "worker"):
                raise RuntimeError("boom")
        self.assertEqual(self.app_files(), [])

    def test_a_name_that_could_leave_the_folder_registers_nothing(self):
        for name in ("../x", "a/b", ".hidden", "", None, "x" * 101, "a\nb"):
            with registry.registered(name, "hold"):
                pass
        self.assertFalse((paths.state_dir() / "apps").exists())
        self.assertFalse((self.tmp / ("x-%d.json" % os.getpid())).exists())

    def test_an_unknown_role_is_a_programming_error(self):
        with self.assertRaisesRegex(ValueError, "unknown role 'gpu'"):
            with registry.registered("gimg", "gpu"):
                pass

    def test_an_interrupt_while_registering_leaves_no_record(self):
        write = registry._write_record

        def write_then_exit(app, state):
            write(app, state)
            raise SystemExit("signal")

        with mock.patch.object(registry, "_write_record", side_effect=write_then_exit):
            with self.assertRaisesRegex(SystemExit, "signal"):
                with registry.registered("gimg", "worker"):
                    self.fail("the body must not run")
        self.assertEqual(self.app_files(), [])
        self.assertNotIn("gimg", registry._active)

    def test_an_interrupt_before_the_entry_is_added_leaves_no_empty_state(self):
        with mock.patch.object(registry, "_active", InterruptedDict()) as active:
            with self.assertRaises(KeyboardInterrupt):
                with registry.registered("gimg", "worker"):
                    self.fail("the body must not run")
            self.assertEqual(active, {})
        self.assertEqual(self.app_files(), [])

    def test_an_interrupt_before_the_entry_is_added_keeps_an_equal_outer_one(self):
        with registry.registered("gimg", "worker", data="/d"):
            interrupted = InterruptedDict(registry._active)
            with mock.patch.object(registry, "_active", interrupted):
                with self.assertRaises(KeyboardInterrupt):
                    with registry.registered("gimg", "worker", data="/d"):
                        self.fail("the body must not run")
                self.assertEqual(len(interrupted["gimg"]["entries"]), 1)
            self.assertEqual(self.mine("gimg")["roles"], ["worker"])
        self.assertEqual(self.app_files(), [])

    def test_an_invalid_port_is_a_programming_error(self):
        for app in ("gimg", "../x"):
            for port in ("8765", 0, 65536, -1, True, 80.0):
                with self.subTest(app=app, port=port):
                    with self.assertRaisesRegex(ValueError, "invalid port"):
                        with registry.registered(app, "server", port=port):
                            pass
        self.assertEqual(self.app_files(), [])
        for port in (1, 65535):
            with registry.registered("gimg", "server", port=port):
                self.assertEqual(js.errors(self.mine("gimg"), APP_SCHEMA, APP_SCHEMA), [])

    def test_readers_report_corrupt_files_as_dead_and_create_nothing(self):
        self.assertEqual(registry.records(), [])
        self.assertEqual(registry.waits(), [])
        self.assertFalse(paths.state_dir().exists())
        (paths.state_dir() / "apps").mkdir(parents=True)
        (paths.state_dir() / "apps" / "x-1.json").write_text("{nope", encoding="utf-8")
        self.assertEqual([(r["record"], r["alive"]) for r in registry.records()], [(None, False)])


class WaitTests(RegistryBase):
    def test_wait_is_written_while_busy_and_removed_on_acquire(self):
        holder = self.holder()
        seen = []

        def on_wait():
            seen.extend(registry.waits())
            holder.kill()

        with machine_lock.hold(on_wait=on_wait, poll_s=0.01, app="gimg", entry=7):
            self.assertEqual(self.wait_files(), [])
        self.assertEqual(len(seen), 1)
        record = seen[0]["record"]
        self.assertTrue(seen[0]["alive"])
        self.assertEqual(js.errors(record, WAIT_SCHEMA, WAIT_SCHEMA), [])
        self.assertEqual((record["app"], record["pid"], record["resource"], record["entry"]),
                         ("gimg", os.getpid(), "gpu", 7))
        self.assertEqual(Path(seen[0]["path"]).name, "%d-gpu.json" % os.getpid())

    def test_wait_is_removed_on_cancel(self):
        self.holder()
        seen = []
        with self.assertRaises(machine_lock.WaitCancelled):
            with machine_lock.hold(should_cancel=lambda: seen.append(self.wait_files()) or True, poll_s=0.01):
                pass
        self.assertEqual(seen, [["%d-gpu.json" % os.getpid()]])
        self.assertEqual(self.wait_files(), [])

    def test_wait_is_removed_on_an_exception(self):
        self.holder()

        def on_wait():
            raise RuntimeError("boom")

        with self.assertRaisesRegex(RuntimeError, "boom"):
            with machine_lock.hold(on_wait=on_wait, poll_s=0.01):
                pass
        self.assertEqual(self.wait_files(), [])

    def test_a_free_lock_and_a_nested_hold_write_no_wait(self):
        with mock.patch.object(registry, "write_wait", wraps=registry.write_wait) as write:
            with machine_lock.hold():
                with machine_lock.hold():
                    pass
        self.assertEqual(write.call_count, 0)

    def test_a_wait_that_cannot_be_written_does_not_stop_the_wait(self):
        holder = self.holder()
        (paths.state_dir() / "waiting").write_text("not a folder", encoding="utf-8")
        with machine_lock.hold(on_wait=holder.kill, poll_s=0.01):
            self.assertEqual(len(machine_lock.held_fds()), 1)
        self.assertEqual(registry.write_wait("../gpu"), None)


class RegistryNeverDecidesTests(RegistryBase):  # invariant 17
    def test_a_broken_registry_mid_wait_never_gives_two_holders(self):
        holder = self.holder()
        procs = [self.spawn(HOLD_STAMPS, str(i)) for i in range(3)]
        state = paths.state_dir()
        deadline = time.monotonic() + 10
        while len(self.wait_files()) < 3 and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(len(self.wait_files()), 3)
        stop = threading.Event()

        def vandal():  # delete, corrupt and replace apps/, waiting/ and the holder record while they wait
            while not stop.is_set():
                for name in ("waiting", "apps"):
                    shutil.rmtree(str(state / name), ignore_errors=True)
                    try:
                        (state / name).write_text("{corrupt", encoding="utf-8")
                    except OSError:
                        pass
                with open(str(paths.machine_lock_path()), "w", encoding="utf-8") as f:
                    f.write("{corrupt")
                time.sleep(0.005)
                for name in ("waiting", "apps"):
                    try:
                        os.unlink(str(state / name))
                    except OSError:
                        pass
                time.sleep(0.005)

        worker = threading.Thread(target=vandal, daemon=True)
        worker.start()
        holder.kill()
        try:
            spans = []
            for proc in procs:
                out = proc.stdout.read().split()
                self.assertEqual(len(out), 2)
                spans.append(tuple(float(x) for x in out))
        finally:
            stop.set()
            worker.join()
        spans.sort()
        for before, after in zip(spans, spans[1:]):
            self.assertLessEqual(before[1], after[0])


class UnreadableProcessTests(unittest.TestCase):
    """R15.2: what `pid_start` and `alive` answer when ``/proc`` or ``kill`` do not."""

    def test_a_stat_that_cannot_be_read_or_parsed_is_no_start_time(self):
        """Invariant that already held (not a fix): `pid_start` answers ``None``, never an exception."""
        with mock.patch.object(registry, "open", create=True, side_effect=PermissionError("denied")) as opened:
            self.assertIsNone(registry.pid_start(os.getpid()))
        opened.assert_called_once_with("/proc/%d/stat" % os.getpid(), "rb")
        for name, raw in (("no parenthesis", b"1 x S"), ("too few fields", b"1 (x) S 2"),
                          ("not a number", b"1 (x) " + b"z " * 30)):
            with self.subTest(name):
                with mock.patch.object(registry, "open", mock.mock_open(read_data=raw), create=True):
                    self.assertIsNone(registry.pid_start(1))
                    self.assertTrue(registry.alive(os.getpid(), 5))  # no start to compare: kill decides

    def test_a_process_of_another_user_exists_and_its_start_still_counts(self):
        """Invariant that already held (not a fix): ``PermissionError`` from ``kill`` means the pid exists."""
        with mock.patch.object(registry.os, "kill", side_effect=PermissionError("not yours")) as kill:
            with mock.patch.object(registry, "pid_start", return_value=100):
                self.assertTrue(registry.alive(4242, None))
                self.assertTrue(registry.alive(4242, 100))
                self.assertFalse(registry.alive(4242, 101))
        self.assertEqual(kill.call_args_list, [mock.call(4242, 0)] * 3)


if __name__ == "__main__":
    unittest.main()
