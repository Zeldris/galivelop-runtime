"""Slots (R12.4, D-19..D-21): capacities, fixed order, invariants 15, 16 and 17 for cpu, hostile files."""
import errno
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from gvrun import machine_lock, paths, registry, slots
from gvrun.errors import GvrunError
from tests import jsonschema_lite as js

ROOT = Path(__file__).resolve().parent.parent
HOLD_STAMPS = (  # invariant 15: holds a cpu slot, saying so in the folder of argv[1], until "go" is there
    "import os, sys, time\n"
    "from gvrun import slots\n"
    "print('ready', flush=True)\n"
    "with slots.hold('cpu', poll_s=0.01, app='t'):\n"
    "    t0 = time.monotonic()\n"
    "    open(os.path.join(sys.argv[1], 'in-%d' % os.getpid()), 'w').close()\n"
    "    while not os.path.exists(os.path.join(sys.argv[1], 'go')): time.sleep(0.01)\n"
    "    t1 = time.monotonic()\n"
    "print(t0, t1, flush=True)\n")
HOLD_LOOP = (  # invariant 16: takes gpu and cpu, in the call order given, many times
    "import sys, time\n"
    "from gvrun import slots\n"
    "names = sys.argv[1].split(',')\n"
    "for _ in range(int(sys.argv[2])):\n"
    "    with slots.hold(names, poll_s=0.002):\n"
    "        assert slots.held() == ['gpu', 'cpu'], slots.held()\n"
    "        time.sleep(0.003)\n"
    "print('done', flush=True)\n")
HOLD_SLEEP = (  # holds the resources given and waits to be killed
    "import sys, time\n"
    "from gvrun import slots\n"
    "with slots.hold(sys.argv[1].split(','), app='other', entry='e1'):\n"
    "    print('held', flush=True)\n"
    "    time.sleep(60)\n")


class SlotBase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.state = self.tmp / "state"
        env = mock.patch.dict(os.environ, {"GALIVELOP_STATE_HOME": str(self.state)})
        env.start()
        self.addCleanup(env.stop)

    def resources(self, capacity=None, raw=None):
        self.state.mkdir(parents=True, exist_ok=True)
        text = raw if raw is not None else json.dumps({"schema": "gvrun.resources/0", "capacity": capacity})
        (self.state / "resources.json").write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    def spawn(self, code, *args):
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        proc = subprocess.Popen([sys.executable, "-c", code, *args], stdout=subprocess.PIPE, text=True,
                                cwd=str(ROOT), env=env, start_new_session=True)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait)
        self.addCleanup(self._kill_group, proc.pid)
        return proc

    @staticmethod
    def _kill_group(pgid):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass

    def held_by_other(self, names):
        proc = self.spawn(HOLD_SLEEP, names)
        self.assertEqual(proc.stdout.readline().strip(), "held")
        return proc

    def assert_code(self, cm, code):
        self.assertEqual(cm.exception.code, code, cm.exception.params)

    def nothing_held(self):
        self.assertEqual(slots.held(), [])
        self.assertEqual(slots.held_fds(), ())
        self.assertFalse(machine_lock.busy())
        for name, cap in slots.known():
            for i in range(cap):
                self.assertFalse(slots.busy(name, i), (name, i))


def max_overlap(spans):
    events = sorted([(t0, 1) for t0, _ in spans] + [(t1, -1) for _, t1 in spans], key=lambda e: (e[0], e[1]))
    now = top = 0
    for _, step in events:
        now += step
        top = max(top, now)
    return top


class CapacityTests(SlotBase):
    """resources.json: one test per hostile case. Each bad case is machine.bad_resources and takes nothing."""

    def bad(self, field, capacity=None, raw=None):
        self.resources(capacity, raw)
        with self.assertRaises(GvrunError) as cm:
            slots.capacities()
        self.assert_code(cm, "machine.bad_resources")
        self.assertEqual(cm.exception.params["field"], field)
        for names in ("cpu", "gpu"):
            with self.assertRaises(GvrunError) as cm:
                with slots.hold(names):
                    self.fail("took %s with a broken resources.json" % names)
            self.assert_code(cm, "machine.bad_resources")
        self.assertFalse((self.state / "slots").exists())
        self.assertFalse((self.state / "gpu.lock").exists())

    def test_defaults_without_file(self):
        self.assertEqual(slots.capacities(), {"gpu": 1, "cpu": 1})
        self.assertFalse(self.state.exists())  # a pure read creates nothing

    def test_file_adds_and_changes(self):
        self.resources({"cpu": 4, "net": 2, "gpu": 1})
        self.assertEqual(slots.capacities(), {"gpu": 1, "cpu": 4, "net": 2})

    def test_unknown_fields_are_ignored(self):
        self.resources(raw=json.dumps({"schema": "gvrun.resources/0", "capacity": {"cpu": 2}, "note": [1, {}]}))
        self.assertEqual(slots.capacities()["cpu"], 2)

    def test_fifo_does_not_hang(self):
        self.state.mkdir(parents=True)
        os.mkfifo(str(self.state / "resources.json"))
        result = []
        t = threading.Thread(target=lambda: result.append(self._code(slots.capacities)), daemon=True)
        t.start()
        t.join(5)
        self.assertFalse(t.is_alive(), "reading a FIFO hung")
        self.assertEqual(result, [("machine.bad_resources", "file")])

    @staticmethod
    def _code(fn):
        try:
            fn()
        except GvrunError as exc:
            return exc.code, exc.params.get("field")
        return None

    def test_directory(self):
        (self.state / "resources.json").mkdir(parents=True)
        self.assertEqual(self._code(slots.capacities), ("machine.bad_resources", "file"))

    def test_too_big(self):
        self.bad("file", raw=json.dumps({"schema": "gvrun.resources/0", "capacity": {"cpu": 2}, "x": "a" * 70000}))

    def test_not_json(self):
        self.bad("json", raw="{nope")

    def test_not_utf8(self):
        self.bad("json", raw=b'{"schema": "gvrun.resources/0", "capacity": {"\xed\xa0\x80": 1}}')

    def test_deep_json(self):
        self.bad("json", raw="[" * 30000 + "]" * 30000)  # under the size cap: the depth is what fails

    def test_not_an_object(self):
        self.bad("json", raw="[1, 2]")

    def test_wrong_schema(self):
        self.bad("schema", raw=json.dumps({"schema": "gvrun.resources/1", "capacity": {"cpu": 2}}))

    def test_old_name_of_the_format(self):
        """P-91a8zn: the copies vendored before the rename only read this one; one file has to serve everybody."""
        self.resources(raw=json.dumps({"schema": "grun.resources/0", "capacity": {"cpu": 2}}))
        self.assertEqual(slots.capacities(), {"gpu": 1, "cpu": 2})

    def test_old_name_of_another_version(self):
        self.bad("schema", raw=json.dumps({"schema": slots.RESOURCES_SCHEMAS[1][:-1] + "1", "capacity": {"cpu": 2}}))

    def test_schema_of_another_type(self):
        self.bad("schema", raw=json.dumps({"schema": ["gvrun.resources/0"], "capacity": {"cpu": 2}}))

    def test_missing_schema(self):
        self.bad("schema", raw=json.dumps({"capacity": {"cpu": 2}}))

    def test_capacity_not_an_object(self):
        self.bad("capacity", raw=json.dumps({"schema": "gvrun.resources/0", "capacity": [["cpu", 2]]}))

    def test_capacity_zero(self):
        self.bad("capacity.cpu", {"cpu": 0})

    def test_capacity_over_64(self):
        self.bad("capacity.cpu", {"cpu": 65})

    def test_capacity_negative(self):
        self.bad("capacity.net", {"net": -1})

    def test_capacity_bool(self):
        self.bad("capacity.cpu", {"cpu": True})

    def test_capacity_float(self):
        self.bad("capacity.cpu", {"cpu": 2.0})

    def test_capacity_string(self):
        self.bad("capacity.cpu", {"cpu": "2"})

    def test_capacity_huge_int(self):
        self.bad("capacity.cpu", {"cpu": 10 ** 30})

    def test_capacity_with_too_many_digits(self):
        self.bad("json", raw='{"schema": "gvrun.resources/0", "capacity": {"cpu": %s}}' % ("9" * 5000))

    def test_gpu_only_one(self):
        self.bad("capacity.gpu", {"gpu": 2})

    def test_name_with_separator(self):
        self.bad("capacity.\"../x\"", {"../x": 1})

    def test_name_dot_first(self):
        self.bad("capacity.\".x\"", {".x": 1})

    def test_name_with_nul(self):
        self.bad('capacity."a\\u0000"', {"a\x00": 1})

    def test_name_with_lone_surrogate(self):
        self.bad('capacity."\\ud800"', raw='{"schema": "gvrun.resources/0", "capacity": {"\\ud800": 1}}')

    def test_duplicate_key(self):
        self.bad("json", raw='{"schema": "gvrun.resources/0", "capacity": {"cpu": 2, "cpu": 3}}')

    def test_unreadable(self):
        self.resources({"cpu": 2})
        os.chmod(str(self.state / "resources.json"), 0)
        self.addCleanup(os.chmod, str(self.state / "resources.json"), 0o600)
        if os.access(str(self.state / "resources.json"), os.R_OK):
            self.skipTest("running as root: the file is readable anyway")
        self.assertEqual(self._code(slots.capacities), ("machine.bad_resources", "file"))


class InterruptedCloseTests(SlotBase):
    def test_a_signal_while_closing_the_free_slots_releases_the_taken_one(self):
        self.resources({"cpu": 3})
        real, fired = os.close, []

        def close(fd):
            slot = "/slots/cpu/" in os.readlink("/proc/self/fd/%d" % fd)
            real(fd)
            if slot and not fired:
                fired.append(fd)
                raise KeyboardInterrupt

        with mock.patch("os.close", close):
            with self.assertRaises(KeyboardInterrupt):  # not the EBADF of a second close
                with slots.hold(["cpu"]):
                    self.fail("the block must not run")
        self.assertTrue(fired)
        self.assertEqual([slots.busy("cpu", i) for i in range(3)], [False, False, False])


class OrderTests(SlotBase):
    def test_fixed_order(self):
        self.assertEqual(slots.ordered(["zeta", "cpu", "alpha", "gpu", "cpu"]), ["gpu", "cpu", "alpha", "zeta"])

    def test_known_in_fixed_order(self):
        self.resources({"zeta": 1, "alpha": 3})
        self.assertEqual(slots.known(), [("gpu", 1), ("cpu", 1), ("alpha", 3), ("zeta", 1)])

    def test_takes_in_fixed_order_and_releases_all(self):
        self.resources({"zeta": 1, "alpha": 1})
        with slots.hold(["zeta", "alpha", "cpu", "gpu"], app="a", entry=7):
            self.assertEqual(slots.held(), ["gpu", "cpu", "alpha", "zeta"])
            self.assertEqual(len(slots.held_fds()), 4)
            self.assertTrue(machine_lock.busy())
        self.nothing_held()

    def test_gpu_first_even_when_called_last(self):
        """Invariant 16: with gpu busy, a call ['cpu', 'gpu'] waits for gpu without having taken cpu."""
        proc = self.held_by_other("gpu")
        waits, cpu_busy = [], []

        def on_wait(resource):
            waits.append(resource)
            cpu_busy.append(slots.busy("cpu", 0))
        with self.assertRaises(slots.WaitCancelled):
            with slots.hold(["cpu", "gpu"], should_cancel=lambda: bool(waits), on_wait=on_wait):
                self.fail("took a busy gpu")
        self.assertEqual(waits, ["gpu"])
        self.assertEqual(cpu_busy, [False])
        proc.kill()

    def test_two_processes_opposite_orders_both_finish(self):
        """Invariant 16: two processes ask for gpu and cpu in opposite call orders, many times: no deadlock."""
        a = self.spawn(HOLD_LOOP, "gpu,cpu", "60")
        b = self.spawn(HOLD_LOOP, "cpu,gpu", "60")
        for proc in (a, b):
            out, _ = proc.communicate(timeout=60)
            self.assertEqual((proc.returncode, out.strip()), (0, "done"))

    def test_repeated_resource_taken_once(self):
        with slots.hold(["cpu", "cpu"]):
            self.assertEqual(slots.held(), ["cpu"])
            self.assertEqual(len(slots.held_fds()), 1)
        self.nothing_held()

    def test_unknown_resource(self):
        with self.assertRaises(GvrunError) as cm:
            with slots.hold(["cpu", "tpu"]):
                self.fail("took an unknown resource")
        self.assert_code(cm, "machine.unknown_resource")
        self.assertEqual(cm.exception.params["resource"], "tpu")
        self.assertEqual(cm.exception.params["known"], "gpu, cpu")
        self.assertFalse(self.state.exists())

    def test_no_resource(self):
        with self.assertRaises(GvrunError) as cm:
            with slots.hold([]):
                self.fail("took nothing")
        self.assert_code(cm, "machine.unknown_resource")

    def test_out_of_order_by_the_same_thread(self):
        self.resources({"alpha": 1, "zeta": 1})
        with slots.hold("cpu"):
            with self.assertRaises(GvrunError) as cm:
                with slots.hold("gpu"):
                    self.fail("took gpu after cpu")
            self.assert_code(cm, "machine.bad_order")
            self.assertEqual(cm.exception.params, {"resource": "gpu", "held": "cpu"})
            with slots.hold(["cpu", "zeta"]):  # cpu again is reentrant; zeta comes after
                self.assertEqual(slots.held(), ["cpu", "zeta"])
                with self.assertRaises(GvrunError) as cm:
                    with slots.hold("alpha"):
                        self.fail("took alpha after zeta")
                self.assertEqual(cm.exception.params, {"resource": "alpha", "held": "zeta"})
            self.assertEqual(slots.held(), ["cpu"])
        self.nothing_held()


class HoldTests(SlotBase):
    def test_holder_record_and_cleared_on_release(self):
        with slots.hold("cpu", app="a", entry="e1") as _:
            record = slots.holder("cpu", 0)
            self.assertEqual({k: record[k] for k in ("schema", "app", "pid", "entry", "resource", "slot")},
                             {"schema": "gvrun.slot/1", "app": "a", "pid": os.getpid(), "entry": "e1",
                              "resource": "cpu", "slot": 0})
        self.assertEqual(paths.slot_path("cpu", 0).read_bytes(), b"")
        self.assertIsNone(slots.holder("cpu", 0))

    def test_reentrant_and_another_thread_waits(self):
        events = []
        with slots.hold("cpu"):
            with slots.hold("cpu"):  # nested: takes nothing, does not wait for itself
                self.assertEqual(len(slots.held_fds()), 1)

            def other():
                with slots.hold("cpu", on_wait=lambda r: events.append(("wait", r)), poll_s=0.01):
                    events.append(("held", slots.held()))
            t = threading.Thread(target=other)
            t.start()
            deadline = time.monotonic() + 5
            while not events and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertEqual(events, [("wait", "cpu")])
            self.assertEqual(slots.held(), ["cpu"])  # the other thread's list is its own
        t.join(5)
        self.assertEqual(events, [("wait", "cpu"), ("held", ["cpu"])])
        self.nothing_held()

    def test_capacity_n_admits_n(self):
        self.resources({"cpu": 2})
        result = []

        def take(cancel):
            try:
                with slots.hold("cpu", should_cancel=lambda: cancel):  # cancels only if it would have to wait
                    result.append([i for i in range(2) if slots.busy("cpu", i)])
            except slots.WaitCancelled:
                result.append("waited")
        with slots.hold("cpu"):  # another thread asks: this one would be reentrant
            t = threading.Thread(target=take, args=(True,))
            t.start()
            t.join(5)
            self.assertEqual(result, [[0, 1]])  # the second slot, without waiting
        self.nothing_held()

    def test_cancel_while_waiting_for_the_second_releases_the_first(self):
        proc = self.held_by_other("cpu")
        waits = []
        with self.assertRaises(slots.WaitCancelled):
            with slots.hold(["gpu", "cpu"], should_cancel=lambda: bool(waits), on_wait=waits.append):
                self.fail("took a busy cpu")
        self.assertEqual(waits, ["cpu"])
        self.nothing_held_here()
        self.assertFalse(machine_lock.busy())
        self.assertEqual(list((self.state / "waiting").iterdir()), [])
        proc.kill()

    def nothing_held_here(self):
        self.assertEqual(slots.held(), [])
        self.assertEqual(slots.held_fds(), ())

    def test_exception_in_the_block_releases_all(self):
        with self.assertRaises(KeyError):
            with slots.hold(["cpu", "gpu"]):
                raise KeyError("boom")
        self.nothing_held()

    def test_unwritable_state_dir_takes_nothing(self):
        (self.tmp / "file").write_text("x")
        os.environ["GALIVELOP_STATE_HOME"] = str(self.tmp / "file" / "state")
        with self.assertRaises(GvrunError) as cm:
            with slots.hold("cpu"):
                self.fail("took a slot it cannot open")
        self.assert_code(cm, "slots.unavailable")
        self.assertIn("Not a directory", cm.exception.params["reason"])
        self.nothing_held_here()

    def test_unopenable_slot_after_gpu_releases_gpu(self):
        self.state.mkdir(parents=True)
        (self.state / "slots").write_text("not a folder")
        with self.assertRaises(GvrunError) as cm:
            with slots.hold(["gpu", "cpu"]):
                self.fail("took cpu")
        self.assert_code(cm, "slots.unavailable")
        self.nothing_held_here()
        self.assertFalse(machine_lock.busy())

    def test_fifo_slot_does_not_hang(self):
        paths.slot_path("cpu", 0).parent.mkdir(parents=True)
        os.mkfifo(str(paths.slot_path("cpu", 0)))
        result = []

        def take():
            try:
                with slots.hold("cpu"):
                    result.append("held")
            except GvrunError as exc:
                result.append((exc.code, exc.params["reason"]))
        t = threading.Thread(target=take, daemon=True)
        t.start()
        t.join(5)
        self.assertFalse(t.is_alive(), "opening a FIFO slot hung")
        self.assertEqual(result, [("slots.unavailable", "not a regular file")])
        self.assertIsNone(slots.busy("cpu", 0))
        self.assertIsNone(slots.holder("cpu", 0))
        self.nothing_held_here()

    def test_symlinked_slot_is_not_followed(self):
        target = self.tmp / "elsewhere"
        target.write_text("keep")
        paths.slot_path("cpu", 0).parent.mkdir(parents=True)
        os.symlink(str(target), str(paths.slot_path("cpu", 0)))
        with self.assertRaises(GvrunError) as cm:
            with slots.hold("cpu"):
                self.fail("took a symlinked slot")
        self.assert_code(cm, "slots.unavailable")
        self.assertEqual(target.read_text(), "keep")

    def test_flock_failing_otherwise(self):
        real = fcntl.flock

        def failing(fd, op):
            if op & fcntl.LOCK_EX:
                raise OSError(errno.ENOLCK, os.strerror(errno.ENOLCK))
            return real(fd, op)
        with mock.patch("gvrun.slots.fcntl.flock", failing):
            with self.assertRaises(GvrunError) as cm:
                with slots.hold("cpu"):
                    self.fail("took a slot whose flock failed")
        self.assert_code(cm, "slots.lock_failed")
        self.assertEqual(cm.exception.params["reason"], os.strerror(errno.ENOLCK))
        self.nothing_held()

    def test_flock_failing_on_gpu(self):
        real = fcntl.flock

        def failing(fd, op):
            if op & fcntl.LOCK_EX:
                raise OSError(errno.ENOLCK, os.strerror(errno.ENOLCK))
            return real(fd, op)
        with mock.patch("gvrun.machine_lock.fcntl.flock", failing):
            with self.assertRaises(GvrunError) as cm:
                with slots.hold(["gpu", "cpu"]):
                    self.fail("took gpu whose flock failed")
        self.assert_code(cm, "slots.lock_failed")
        self.assertEqual(cm.exception.params["path"], str(paths.machine_lock_path()))
        self.nothing_held()

    def test_slot_files_never_removed(self):
        self.resources({"cpu": 2})
        with slots.hold("cpu"):
            pass
        inodes = [paths.slot_path("cpu", i).stat().st_ino for i in range(2)]
        with slots.hold("cpu"):
            pass
        self.assertEqual([paths.slot_path("cpu", i).stat().st_ino for i in range(2)], inodes)

    def test_held_fds_cover_gpu_and_slots(self):
        with slots.hold(["gpu", "cpu"]):
            fds = slots.held_fds()
            self.assertEqual(len(fds), 2)
            self.assertEqual(fds[0], machine_lock.held_fds()[0])


class ProtocolTests(SlotBase):
    def test_holder_record_matches_its_schema(self):
        schema = json.loads((ROOT / "schemas" / "gvrun.slot.1.json").read_text(encoding="utf-8"))
        with slots.hold("cpu", app="a", entry=3):
            record = json.loads(paths.slot_path("cpu", 0).read_text(encoding="utf-8"))
        self.assertEqual(js.errors(record, schema, schema), [])
        self.assertEqual(sorted(record), sorted(schema["required"]))

    def test_resources_schema_says_what_the_code_does(self):
        schema = json.loads((ROOT / "schemas" / "gvrun.resources.0.json").read_text(encoding="utf-8"))
        capacity = schema["properties"]["capacity"]
        self.assertEqual(schema["properties"]["schema"]["enum"], list(slots.RESOURCES_SCHEMAS))
        self.assertEqual(capacity["additionalProperties"]["maximum"], slots.MAX_CAPACITY)
        self.assertEqual(capacity["properties"]["gpu"]["const"], 1)
        self.assertEqual(capacity["propertyNames"]["pattern"], "^%s$" % registry.NAME_RE.pattern)
        self.assertIn("at most %d KiB" % (slots.MAX_RESOURCES_BYTES // 1024), schema["description"])


class ReadTests(SlotBase):
    def test_reads_create_nothing(self):
        self.assertEqual(slots.slots_status("cpu", 2), [{"slot": 0, "busy": False, "holder": None},
                                                        {"slot": 1, "busy": False, "holder": None}])
        self.assertEqual(slots.slots_status("gpu", 1), [{"slot": 0, "busy": False, "holder": None}])
        self.assertFalse(self.state.exists())

    def test_other_process_holder(self):
        proc = self.held_by_other("gpu,cpu")
        status = slots.slots_status("cpu", 1)[0]
        self.assertTrue(status["busy"])
        self.assertEqual((status["holder"]["app"], status["holder"]["entry"], status["holder"]["pid"]),
                         ("other", "e1", proc.pid))
        gpu = slots.slots_status("gpu", 1)[0]
        self.assertEqual((gpu["busy"], gpu["holder"]["schema"]), (True, "gvrun.lock/1"))
        proc.kill()


class OverCapacityTests(SlotBase):
    """Q-77: the slots at or above a lowered capacity that are still held; bounded and a pure read."""

    def test_nothing_without_the_folder_and_creates_nothing(self):
        self.assertEqual(slots.over_capacity("cpu", 1), [])
        self.assertEqual(slots.over_capacity("gpu", 1), [])
        self.assertFalse(self.state.exists())

    def test_a_slots_folder_that_is_a_file_lists_nothing(self):
        paths.slot_path("cpu", 0).parent.parent.mkdir(parents=True)
        paths.slot_path("cpu", 0).parent.write_bytes(b"")
        self.assertEqual(slots.over_capacity("cpu", 1), [])

    def test_an_unreadable_slots_folder_lists_nothing(self):
        if os.geteuid() == 0:
            self.skipTest("root reads any folder")
        folder = paths.slot_path("cpu", 0).parent
        folder.mkdir(parents=True)
        (folder / "1.lock").write_bytes(b"")
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o700)
        self.assertEqual(slots.over_capacity("cpu", 1), [])

    def test_only_indices_from_the_capacity_below_64_are_looked_at(self):
        seen = []
        real = os.lstat
        with mock.patch.object(slots.os, "lstat", side_effect=lambda p: seen.append(p) or real(p)):
            slots.over_capacity("cpu", 3)
        self.assertEqual(seen, [str(paths.slot_path("cpu", i)) for i in range(3, slots.MAX_CAPACITY)])

    def test_only_regular_files_are_probed(self):
        folder = paths.slot_path("cpu", 0).parent
        folder.mkdir(parents=True)
        os.mkfifo(str(folder / "1.lock"))
        (folder / "2.lock").write_bytes(b"")
        with mock.patch.object(slots, "probe", return_value=(True, {})) as probe:
            self.assertEqual(slots.over_capacity("cpu", 1), [{"slot": 2, "busy": True, "holder": {}}])
        probe.assert_called_once_with("cpu", 2)

    def test_held_by_another_process_after_lowering(self):
        self.resources({"cpu": 2})
        paths.slot_path("cpu", 0).parent.mkdir(parents=True)
        paths.slot_path("cpu", 0).write_bytes(b"")
        other = os.open(str(paths.slot_path("cpu", 0)), os.O_RDWR)
        self.addCleanup(os.close, other)
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)  # slot 0 busy here: the next holder gets slot 1
        proc2 = self.held_by_other("cpu")
        self.resources({"cpu": 1})
        (high,) = slots.over_capacity("cpu", 1)
        self.assertEqual((high["slot"], high["busy"], high["holder"]["pid"]), (1, True, proc2.pid))
        proc2.kill()
        proc2.wait()
        self.assertEqual(slots.over_capacity("cpu", 1), [])  # released: the file stays and is not listed


class ProbeTests(SlotBase):
    """R12.4 review: one slot probed once, so `busy` and `holder` agree when the holder leaves in between."""

    def test_released_between_the_probe_and_the_read_is_free(self):
        with mock.patch.object(slots, "busy", side_effect=[True, False]):
            self.assertEqual(slots.slots_status("cpu", 1), [{"slot": 0, "busy": False, "holder": None}])

    def test_gpu_released_between_the_probe_and_the_read_is_free(self):
        with mock.patch.object(machine_lock, "busy", side_effect=[True, False, False]):
            self.assertEqual(slots.slots_status("gpu", 1), [{"slot": 0, "busy": False, "holder": None}])


class HolderRecordTests(SlotBase):
    """An invalid holder record reads as {} (the slot is still busy). One test per case."""

    def setUp(self):
        super().setUp()
        self.proc = self.held_by_other("cpu")
        self.good = slots.holder("cpu", 0)
        self.assertEqual(self.good["pid"], self.proc.pid)

    def write(self, data):
        raw = data if isinstance(data, bytes) else (data if isinstance(data, str) else json.dumps(data)).encode()
        fd = os.open(str(paths.slot_path("cpu", 0)), os.O_WRONLY)  # in place: never replaced
        try:
            os.ftruncate(fd, 0)
            os.write(fd, raw)
        finally:
            os.close(fd)
        return slots.holder("cpu", 0)

    def changed(self, **fields):
        return self.write(dict(self.good, **fields))

    def test_unknown_fields_dropped(self):
        self.assertEqual(self.changed(extra=[1]), self.good)

    def test_empty(self):
        self.assertEqual(self.write(b""), {})

    def test_garbage(self):
        self.assertEqual(self.write(b"\xff\xfe garbage"), {})

    def test_not_an_object(self):
        self.assertEqual(self.write([1, 2]), {})

    def test_deep(self):
        self.assertEqual(self.write("[" * 30000 + "]" * 30000), {})

    def test_too_big(self):
        self.assertEqual(self.changed(app="a" * 70000), {})

    def test_other_schema(self):
        self.assertEqual(self.changed(schema="gvrun.lock/1"), {})

    def test_pid_bool(self):
        self.assertEqual(self.changed(pid=True), {})

    def test_pid_huge(self):
        self.assertEqual(self.changed(pid=10 ** 30), {})

    def test_pid_too_many_digits(self):
        self.assertEqual(self.write(json.dumps(self.good).replace('"pid": %d' % self.good["pid"],
                                                                 '"pid": ' + "9" * 5000)), {})

    def test_slot_bool(self):
        self.assertEqual(self.changed(slot=False), {})

    def test_slot_other(self):
        self.assertEqual(self.changed(slot=1), {})

    def test_resource_other(self):
        self.assertEqual(self.changed(resource="gpu"), {})

    def test_since_bad(self):
        self.assertEqual(self.changed(since="yesterday"), {})

    def test_app_nul(self):
        self.assertEqual(self.changed(app="a\x00b"), {})

    def test_app_lone_surrogate(self):
        self.assertEqual(self.write(json.dumps(self.good).replace('"app": "other"', '"app": "\\ud800"')), {})

    def test_entry_list(self):
        self.assertEqual(self.changed(entry=[1]), {})

    def test_entry_int(self):
        self.assertEqual(self.changed(entry=5)["entry"], 5)


class UnreadableSlotTests(SlotBase):
    """R15.2: a slot file or a record that cannot be read, written or locked. Invariants that already held."""

    @staticmethod
    def on_slot(name, error, when=lambda: True):
        """Patch ``os.<name>`` so that it raises `error` on the descriptors of cpu slots while `when` is true."""
        real = getattr(os, name)

        def fake(fd, *args):
            if when() and "/slots/cpu/" in os.readlink("/proc/self/fd/%d" % fd):
                raise OSError(error, os.strerror(error))
            return real(fd, *args)

        return mock.patch("os." + name, fake)

    def test_a_slot_that_cannot_be_statted_is_unavailable_and_closed(self):
        """Invariant that already held: ``slots.unavailable`` with the system's reason, no descriptor left open."""
        before = len(os.listdir("/proc/self/fd"))
        with self.on_slot("fstat", errno.EIO):
            with self.assertRaises(GvrunError) as cm:
                with slots.hold("cpu"):
                    self.fail("took a slot it cannot stat")
        self.assert_code(cm, "slots.unavailable")
        self.assertEqual(cm.exception.params["reason"], os.strerror(errno.EIO))
        self.assertEqual(cm.exception.params["path"], str(paths.slot_path("cpu", 0)))
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)
        self.nothing_held()

    def test_a_record_that_cannot_be_written_does_not_lose_the_slot(self):
        """Invariant that already held (17): the record is informative; the slot is taken and released without it."""
        with self.on_slot("ftruncate", errno.ENOSPC):
            with slots.hold("cpu", app="a"):
                self.assertEqual(slots.probe("cpu", 0), (True, {}))
        self.nothing_held()

    def test_a_record_that_cannot_be_cleared_still_releases_the_slot(self):
        """Invariant that already held: a failed ftruncate on release leaves a stale record, never a held slot."""
        leaving = []
        with self.on_slot("ftruncate", errno.EIO, when=lambda: bool(leaving)):
            with slots.hold("cpu", app="a"):
                leaving.append(True)
        self.assertEqual(json.loads(paths.slot_path("cpu", 0).read_bytes())["app"], "a")  # it did fail
        self.assertIsNone(slots.holder("cpu", 0))
        self.nothing_held()

    def test_busy_cannot_tell_for_a_name_that_is_not_safe(self):
        """Invariant that already held: unknown (None), and nothing is created."""
        self.assertIsNone(slots.busy("../cpu", 0))
        self.assertFalse(self.state.exists())

    def test_busy_cannot_tell_for_a_slot_that_cannot_be_opened(self):
        """Invariant that already held: a symlink (not followed) is unknown, not free."""
        paths.slot_path("cpu", 0).parent.mkdir(parents=True)
        os.symlink(str(self.tmp / "target"), str(paths.slot_path("cpu", 0)))
        self.assertIsNone(slots.busy("cpu", 0))
        self.assertIsNone(slots.holder("cpu", 0))

    def test_busy_cannot_tell_when_flock_fails_otherwise(self):
        """Invariant that already held: ENOLCK is neither free nor busy."""
        paths.slot_path("cpu", 0).parent.mkdir(parents=True)
        paths.slot_path("cpu", 0).touch()
        failure = OSError(errno.ENOLCK, os.strerror(errno.ENOLCK))
        with mock.patch("gvrun.slots.fcntl.flock", side_effect=failure):
            self.assertIsNone(slots.busy("cpu", 0))
            self.assertEqual(slots.probe("cpu", 0), (None, None))

    def test_a_record_that_stopped_being_a_regular_file_reads_as_no_record(self):
        """Invariant that already held: the slot changes to a FIFO between the probe and the read (`busy` faked);
        the read neither hangs nor gives a record."""
        paths.slot_path("cpu", 0).parent.mkdir(parents=True)
        fifo = str(paths.slot_path("cpu", 0))
        os.mkfifo(fifo)
        # A valid record waits inside the FIFO: only the type check keeps it from being read.
        writer = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
        self.addCleanup(os.close, writer)
        os.write(writer, json.dumps({"schema": "gvrun.slot/1", "app": "a", "pid": os.getpid(), "entry": "e1",
                                     "resource": "cpu", "slot": 0, "since": "2026-01-01T00:00:00Z"}).encode())
        before = len(os.listdir("/proc/self/fd"))
        with mock.patch.object(slots, "busy", return_value=True):
            self.assertEqual(slots.probe("cpu", 0), (True, {}))
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_gpu_has_no_second_slot(self):
        """Invariant that already held: ``gpu`` index 1 is free and without a holder, even with gpu taken."""
        with slots.hold("gpu"):
            self.assertEqual(slots.probe("gpu", 1), (False, None))
            self.assertIs(slots.busy("gpu", 1), False)


class InvariantTests(SlotBase):
    def run_three(self, during=None):
        """Three subprocesses ask for cpu with capacity 2; returns their [t0, t1] spans.

        The holders do not leave until two of them are in (however late they start on a loaded machine), and a third
        has had time to get in by mistake."""
        self.resources({"cpu": 2})
        gate = self.tmp / "gate"
        gate.mkdir()
        procs = [self.spawn(HOLD_STAMPS, str(gate)) for _ in range(3)]
        for proc in procs:
            self.assertEqual(proc.stdout.readline().strip(), "ready")
        deadline = time.monotonic() + 30
        while len(list(gate.glob("in-*"))) < 2:
            self.assertLess(time.monotonic(), deadline, "two holders were never in at once")
            time.sleep(0.01)
        if during is not None:
            during()
        time.sleep(0.4)
        self.assertEqual(len(list(gate.glob("in-*"))), 2)  # never three
        (gate / "go").touch()
        spans = []
        for proc in procs:
            self.assertEqual(proc.wait(timeout=30), 0)
            # Not communicate(timeout=...): it reads the descriptor and loses what readline() already buffered.
            spans.append(tuple(float(x) for x in proc.stdout.read().split()))
        return spans

    def test_15_capacity_two_three_processes(self):
        spans = self.run_three()
        self.assertEqual(max_overlap(spans), 2, spans)  # two at once, never three

    def test_17_broken_registry_while_waiting(self):
        def vandal():
            deadline = time.monotonic() + 1.0
            while time.monotonic() < deadline:
                for folder in ("waiting", "apps"):
                    shutil.rmtree(str(self.state / folder), ignore_errors=True)
                    (self.state / folder).mkdir(exist_ok=True)
                    (self.state / folder / "1-cpu.json").write_text("{broken")
                for i in range(2):  # the holder records, corrupted in place
                    path = paths.slot_path("cpu", i)
                    if path.exists():
                        fd = os.open(str(path), os.O_WRONLY)
                        try:
                            os.write(fd, b"\x00garbage{")
                        finally:
                            os.close(fd)
                time.sleep(0.02)
        spans = self.run_three(vandal)
        self.assertLessEqual(max_overlap(spans), 2, spans)


if __name__ == "__main__":
    unittest.main()
