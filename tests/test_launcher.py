import fcntl
import io
import os
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from gvrun import launcher as launcher_module
from gvrun import paths, queue
from gvrun.errors import GvrunError
from gvrun.launcher import Launcher

COMMAND = ["python", "-m", "app", "work"]


class FakeProc:
    def __init__(self, code=None):
        self.code = code

    def poll(self):
        return self.code


class LauncherBase(unittest.TestCase):
    def setUp(self):
        children = mock.patch.dict(launcher_module._children, clear=True)  # no child or backoff crosses tests
        children.start()
        self.addCleanup(children.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.q = queue.Queue(self.root / "data")
        self.log_path = self.root / "worker.log"
        self.now = 1000.0
        self.procs = []
        self.popen = mock.Mock(side_effect=self._spawn)
        self.launcher = Launcher(self.q, COMMAND, log_path=self.log_path, popen=self.popen, clock=lambda: self.now)
        self.q.enqueue([{"project": "p"}])

    def _spawn(self, *args, **kwargs):
        proc = FakeProc()
        self.procs.append(proc)
        return proc

    def _consume(self):
        entry = self.q.claim()
        self.q.finish(entry["id"], "done")

    def _other_launcher(self, q):
        return Launcher(q, COMMAND, log_path=self.log_path, popen=self.popen, clock=lambda: self.now)


class LaunchTests(LauncherBase):
    def test_launches_the_injected_command_detached(self):
        self.assertTrue(self.launcher.maybe_launch())
        self.popen.assert_called_once()
        args, kwargs = self.popen.call_args
        self.assertEqual(args[0], COMMAND)
        self.assertTrue(kwargs["start_new_session"])
        self.assertIsNotNone(kwargs["stdin"])
        self.assertTrue(self.log_path.exists())

    def test_two_calls_launch_one_worker(self):
        self.assertTrue(self.launcher.maybe_launch())
        self.assertFalse(self.launcher.maybe_launch())
        self.assertEqual(self.popen.call_count, 1)

    def test_threads_racing_launch_one_worker(self):
        threads = [threading.Thread(target=self.launcher.maybe_launch) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(self.popen.call_count, 1)

    def test_nothing_runnable_launches_nothing(self):
        self.q.clear()
        self.assertFalse(self.launcher.maybe_launch())
        self.popen.assert_not_called()

    def test_held_entries_are_not_runnable(self):
        q = queue.Queue(self.root / "data", held=lambda e: "waiting")
        launcher = Launcher(q, COMMAND, log_path=self.log_path, popen=self.popen)
        self.assertFalse(launcher.maybe_launch())
        self.popen.assert_not_called()

    def test_paused_queue_launches_nothing_then_resumes(self):
        self.q.pause()
        self.assertFalse(self.launcher.maybe_launch())
        self.q.resume()
        self.assertTrue(self.launcher.maybe_launch())

    def test_a_live_worker_blocks_the_launch(self):
        path = paths.worker_lock_path(self.q.data)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        self.assertFalse(self.launcher.maybe_launch())
        self.popen.assert_not_called()

    def test_unknown_lock_state_launches_nothing(self):
        with mock.patch.object(self.q, "worker_alive", return_value=None):
            self.assertFalse(self.launcher.maybe_launch())
        self.popen.assert_not_called()

    def test_relaunches_after_a_clean_exit(self):
        self.assertTrue(self.launcher.maybe_launch())
        self._consume()
        self.q.enqueue([{"project": "p"}])
        self.procs[0].code = 0
        self.assertTrue(self.launcher.maybe_launch())
        self.assertEqual(self.popen.call_count, 2)

    def test_a_clean_exit_that_consumed_part_of_the_queue_relaunches_at_once(self):
        self.q.enqueue([{"project": "p"}])
        self.assertTrue(self.launcher.maybe_launch())
        self._consume()
        self.procs[0].code = 0
        self.assertTrue(self.launcher.maybe_launch())


class SweepTests(LauncherBase):
    def test_idle_entries_with_an_expired_backoff_are_dropped(self):
        other = queue.Queue(self.root / "other")
        other.enqueue([{"project": "p"}])
        self.assertTrue(self._other_launcher(other).maybe_launch())
        self.procs[0].code = 0
        self.q.clear()
        self.assertFalse(self._other_launcher(other).maybe_launch())  # judged: backoff set, child gone
        self.assertIn(Path(other.data).resolve(), launcher_module._children)
        self.now += self.launcher.retry_after_s + 1
        self.launcher.maybe_launch()
        self.assertNotIn(Path(other.data).resolve(), launcher_module._children)
        self.assertIn(self.launcher._key, launcher_module._children)

    def test_a_pause_before_the_claim_is_not_a_failure(self):
        self.assertTrue(self.launcher.maybe_launch())
        self.q.pause()
        self.procs[0].code = 0
        self.assertFalse(self.launcher.maybe_launch())
        self.q.resume()
        self.assertTrue(self.launcher.maybe_launch())  # no wait for retry_after_s
        self.assertEqual(self.popen.call_count, 2)

    def test_a_started_child_is_reaped_by_a_thread(self):
        waited = threading.Event()
        proc = FakeProc()
        proc.wait = waited.set
        self.popen.side_effect = lambda *a, **k: proc
        self.assertTrue(self.launcher.maybe_launch())
        self.assertTrue(waited.wait(timeout=10))


class SharedQueueTests(LauncherBase):
    def test_two_launchers_on_one_queue_launch_one_worker(self):
        same = queue.Queue(self.root / "data" / ".." / "data")
        self.assertTrue(self.launcher.maybe_launch())
        self.assertFalse(self._other_launcher(same).maybe_launch())
        self.assertEqual(self.popen.call_count, 1)

    def test_two_launchers_on_one_queue_share_the_backoff(self):
        other = self._other_launcher(self.q)
        self.assertTrue(self.launcher.maybe_launch())
        self.procs[0].code = 1
        self.assertFalse(other.maybe_launch())
        self.assertFalse(self.launcher.maybe_launch())
        self.now += self.launcher.retry_after_s + 1
        self.assertTrue(self.launcher.maybe_launch())
        self.assertEqual(self.popen.call_count, 2)

    def test_queues_in_different_folders_are_independent(self):
        q = queue.Queue(self.root / "other")
        q.enqueue([{"project": "p"}])
        self.assertTrue(self.launcher.maybe_launch())
        self.assertTrue(self._other_launcher(q).maybe_launch())
        self.assertEqual(self.popen.call_count, 2)


class LogTests(LauncherBase):
    def setUp(self):
        super().setUp()
        self.addCleanup(os.umask, os.umask(0o022))

    def _mode(self):
        return stat.S_IMODE(os.stat(self.log_path).st_mode)

    def test_the_log_is_created_private(self):
        self.assertTrue(self.launcher.maybe_launch())
        self.assertEqual(self._mode(), 0o600)

    def test_an_existing_log_keeps_its_mode(self):
        self.log_path.touch()
        os.chmod(self.log_path, 0o640)
        self.assertTrue(self.launcher.maybe_launch())
        self.assertEqual(self._mode(), 0o640)

    def test_the_missing_log_folder_is_created(self):
        self.launcher.log_path = self.root / "logs" / "deep" / "worker.log"
        self.assertTrue(self.launcher.maybe_launch())
        self.assertTrue(self.launcher.log_path.exists())

    def test_a_log_folder_that_cannot_be_created_is_reported_not_raised(self):
        (self.root / "file").touch()
        self.launcher.log_path = self.root / "file" / "worker.log"
        err = io.StringIO()
        with redirect_stderr(err):
            self.assertFalse(self.launcher.maybe_launch())
        self.assertIn("FileExistsError", err.getvalue())  # the mkdir failed, not something else
        self.assertIn(str(self.root / "file"), err.getvalue())
        self.assertEqual(self.launcher.last_error.split(":")[0], "FileExistsError")
        self.assertIn(str(self.root / "file"), self.launcher.last_error)
        self.popen.assert_not_called()

    def test_a_relative_data_folder_keeps_one_child_after_a_chdir(self):
        old = os.getcwd()
        self.addCleanup(os.chdir, old)
        os.chdir(self.root)
        launcher = Launcher(queue.Queue("rel-data"), COMMAND, log_path=self.log_path, popen=self.popen)
        launcher.queue.enqueue([{}])
        self.popen.return_value = FakeProc()
        self.assertTrue(launcher.maybe_launch())
        other = self.root / "elsewhere"
        other.mkdir()
        os.chdir(other)
        self.assertFalse(launcher.maybe_launch())  # same child, still alive: not a second one
        self.assertEqual(self.popen.call_count, 1)
        self.assertEqual(list(launcher_module._children), [self.root / "rel-data"])

    def test_the_log_descriptor_is_closed_after_a_launch_and_after_a_failure(self):
        seen = []

        def spawn(*args, **kwargs):
            out = kwargs["stdout"]
            seen.append(out if isinstance(out, int) else out.fileno())
            os.fstat(seen[-1])  # open while the child is being started
            if len(seen) == 1:
                raise OSError("no such program")
            return FakeProc()

        self.popen.side_effect = spawn
        with redirect_stderr(io.StringIO()):
            self.assertFalse(self.launcher.maybe_launch())
        with self.assertRaises(OSError):
            os.fstat(seen[0])
        self.assertTrue(self.launcher.maybe_launch())
        with self.assertRaises(OSError):
            os.fstat(seen[1])


class RealProcessTests(LauncherBase):
    """Smoke test against the real `subprocess.Popen`. The child blocks on a lock the test holds."""

    CHILD = ("import fcntl, os, sys\n"
             "fd = os.open(sys.argv[1], os.O_RDWR)\n"
             "fcntl.flock(fd, fcntl.LOCK_EX)\n"
             "print('child-out', flush=True)\n"
             "print('child-err', file=sys.stderr, flush=True)\n")

    def test_a_real_child_appends_to_the_log_and_blocks_a_second_launch(self):
        gate = self.root / "gate"
        fd = os.open(str(gate), os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)
        children = []

        def kill_children():
            for proc in children:
                if proc.poll() is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait(timeout=30)

        self.addCleanup(kill_children)  # runs before the gate is closed

        def spawn(*args, **kwargs):
            children.append(subprocess.Popen(*args, **kwargs))
            return children[-1]

        self.log_path.write_text("before\n", encoding="utf-8")
        launcher = Launcher(self.q, [sys.executable, "-c", self.CHILD, str(gate)], log_path=self.log_path,
                            popen=spawn)
        self.assertTrue(launcher.maybe_launch())
        self.assertFalse(launcher.maybe_launch())
        self.assertIsNone(children[0].poll())
        fcntl.flock(fd, fcntl.LOCK_UN)
        self.assertEqual(children[0].wait(timeout=30), 0)
        self.assertEqual(self.log_path.read_text(encoding="utf-8").splitlines(),
                         ["before", "child-out", "child-err"])
        self._consume()
        self.q.enqueue([{"project": "p"}])
        self.assertTrue(launcher.maybe_launch())
        self.assertEqual(children[1].wait(timeout=30), 0)
        self.assertEqual(len(children), 2)


class FailureTests(LauncherBase):
    def test_a_failing_worker_is_not_relaunched_in_a_loop(self):
        self.assertTrue(self.launcher.maybe_launch())
        self.procs[0].code = 1
        self.assertFalse(self.launcher.maybe_launch())
        self.now += self.launcher.retry_after_s - 1
        self.assertFalse(self.launcher.maybe_launch())
        self.assertEqual(self.popen.call_count, 1)
        self.now += 2
        self.assertTrue(self.launcher.maybe_launch())
        self.assertEqual(self.popen.call_count, 2)

    def test_a_clean_exit_that_consumed_nothing_backs_off(self):
        self.assertTrue(self.launcher.maybe_launch())
        self.procs[0].code = 0
        self.assertFalse(self.launcher.maybe_launch())
        self.now += self.launcher.retry_after_s - 1
        self.assertFalse(self.launcher.maybe_launch())
        self.assertEqual(self.popen.call_count, 1)
        self.now += 2
        self.assertTrue(self.launcher.maybe_launch())

    def test_new_entries_do_not_hide_that_nothing_was_consumed(self):
        self.assertTrue(self.launcher.maybe_launch())
        self.q.enqueue([{"project": "p"}])
        self.procs[0].code = 0
        self.assertFalse(self.launcher.maybe_launch())
        self.assertEqual(self.popen.call_count, 1)

    def test_the_same_error_after_a_successful_launch_is_reported_again(self):
        err = io.StringIO()
        with redirect_stderr(err):
            self.popen.side_effect = OSError("no such program")
            self.assertFalse(self.launcher.maybe_launch())
            self.popen.side_effect = self._spawn
            self.assertTrue(self.launcher.maybe_launch())
            self.assertIsNone(self.launcher.last_error)
            self._consume()
            self.q.enqueue([{"project": "p"}])
            self.procs[0].code = 0
            self.popen.side_effect = OSError("no such program")
            self.assertFalse(self.launcher.maybe_launch())
        self.assertEqual(err.getvalue().count("no such program"), 2)

    def test_a_launch_error_is_reported_once_and_never_raised(self):
        self.popen.side_effect = OSError("no such program")
        err = io.StringIO()
        with redirect_stderr(err):
            for _ in range(3):
                self.assertFalse(self.launcher.maybe_launch())
        lines = [x for x in err.getvalue().splitlines() if x]
        self.assertEqual(len(lines), 1)
        self.assertIn("no such program", lines[0])

    def test_a_queue_error_is_reported_once_and_never_raised(self):
        with mock.patch.object(self.q, "list_runnable", side_effect=GvrunError("queue.corrupt", path="x")):
            err = io.StringIO()
            with redirect_stderr(err):
                for _ in range(3):
                    self.assertFalse(self.launcher.maybe_launch())
        self.assertEqual(len([x for x in err.getvalue().splitlines() if x]), 1)

    def test_a_different_error_is_reported_again(self):
        err = io.StringIO()
        with redirect_stderr(err):
            self.popen.side_effect = OSError("first")
            self.launcher.maybe_launch()
            self.popen.side_effect = OSError("second")
            self.launcher.maybe_launch()
        text = err.getvalue()
        self.assertIn("first", text)
        self.assertIn("second", text)


if __name__ == "__main__":
    unittest.main()
