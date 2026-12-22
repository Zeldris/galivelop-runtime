import fcntl
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from gvrun import doctor, fsutil, i18n, machine_lock, paths, registry, slots
from gvrun.errors import GvrunError
from tests.fake_ollama import FakeOllama, closed_url, hanging_url
from tests.test_quota import without_shipped_table

ROOT = Path(__file__).resolve().parent.parent
HOLD_EX = (  # another process holding a lock file exclusively
    "import fcntl, os, sys, time\n"
    "fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600)\n"
    "fcntl.flock(fd, fcntl.LOCK_EX)\n"
    "print('held', flush=True)\n"
    "time.sleep(60)\n")
HOLD_MACHINE = (  # takes the machine lock through gvrun
    "from gvrun import machine_lock\n"
    "with machine_lock.hold(app='gimg', entry='7'):\n"
    "    print('held', flush=True)\n"
    "    import time; time.sleep(60)\n")


def tree(root: Path) -> list:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*")) if root.exists() else []


class DoctorBase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.state = self.tmp / "state"
        self.data = self.tmp / "data"
        env = mock.patch.dict(os.environ, {"GALIVELOP_STATE_HOME": str(self.state), "GVOICE_STATE_HOME": "",
                                           "GVRUN_OLLAMA_URL": closed_url()})  # never the real Ollama
        env.start()
        self.addCleanup(env.stop)
        without_shipped_table(self)  # the subprocess tests only look at problems, which a stale table never adds

    def spawn(self, code, *args):
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        proc = subprocess.Popen([sys.executable, "-c", code, *args], stdout=subprocess.PIPE, text=True,
                                cwd=str(ROOT), env=env)
        self.addCleanup(proc.stdout.close)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        self.assertEqual(proc.stdout.readline().strip(), "held")
        return proc

    def hold(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        return self.spawn(HOLD_EX, str(path))

    def write_queue(self, entries, next_id=10):
        self.data.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"nextId": next_id, "entries": entries})
        paths.queue_path(self.data).write_text(text, encoding="utf-8")
        return text.encode("utf-8")

    @staticmethod
    def entry(i, state, **extra):
        return dict({"id": i, "position": i, "state": state}, **extra)

    def codes(self, report):
        return [p["code"] for p in report["problems"]]


class DiagnoseTests(DoctorBase):
    def test_unsearchable_folder_does_not_raise(self):
        real = Path.exists

        def denied(path):
            if str(path).startswith(str(self.data)):
                raise PermissionError(13, "denied")
            return real(path)

        with mock.patch.object(Path, "exists", denied):
            report = doctor.diagnose(self.data)
        self.assertIs(report["queue"]["paused"], False)
        self.assertTrue(all(lock["exists"] is False for lock in report["locks"]))
    def test_nothing_created_nothing_written(self):
        self.tmp.joinpath("data").mkdir()
        before = tree(self.tmp)
        report = doctor.diagnose(self.data)
        self.assertEqual(tree(self.tmp), before)
        self.assertFalse(self.state.exists())
        self.assertEqual(report["problems"], [])
        self.assertFalse(report["machine"]["busy"])
        self.assertIsNone(report["machine"]["holder"])
        self.assertFalse(report["queue"]["exists"])
        self.assertTrue(report["queue"]["readable"])
        self.assertEqual(report["orphans"], [])
        self.assertEqual([l["name"] for l in report["locks"]], ["worker.lock", "queue.json.lock", "serve.lock"])
        self.assertTrue(all(l["held"] is False and l["exists"] is False for l in report["locks"]))

    def test_missing_data_folder_creates_nothing(self):
        report = doctor.diagnose(self.data)
        self.assertFalse(self.data.exists())
        self.assertEqual(report["problems"], [])

    def test_machine_lock_held_elsewhere(self):
        self.spawn(HOLD_MACHINE)
        report = doctor.diagnose(self.data)
        self.assertTrue(report["machine"]["busy"])
        self.assertEqual(report["machine"]["holder"]["app"], "gimg")
        self.assertEqual(report["machine"]["holder"]["entry"], "7")
        self.assertEqual(report["machine"]["path"], str(paths.machine_lock_path()))
        self.assertEqual(report["problems"], [])

    def test_machine_holder_without_record(self):
        self.hold(paths.machine_lock_path())
        report = doctor.diagnose(self.data)
        self.assertTrue(report["machine"]["busy"])
        self.assertEqual(report["machine"]["holder"], {})
        self.assertIn("doctor.machine_holder_unknown", self.codes(report))

    def test_queue_counts_order_and_pause(self):
        self.write_queue([
            self.entry(1, "done"), self.entry(2, "failed"), self.entry(3, "cancelled"),
            self.entry(4, "queued", position=9), self.entry(5, "queued", position=2), self.entry(6, "running")])
        self.hold(paths.worker_lock_path(self.data))
        paths.pause_path(self.data).write_text("x\n")
        report = doctor.diagnose(self.data)
        q = report["queue"]
        self.assertTrue(q["exists"] and q["readable"] and q["paused"])
        self.assertEqual(q["counts"], {"queued": 2, "running": 1, "done": 1, "failed": 1, "cancelled": 1})
        self.assertEqual(q["queued"], [5, 4])
        self.assertEqual(q["running"], [6])
        self.assertIsNone(q["error"])
        self.assertEqual(report["orphans"], [])

    def test_not_paused(self):
        self.write_queue([])
        self.assertFalse(doctor.diagnose(self.data)["queue"]["paused"])

    def test_orphan_reported_and_queue_untouched(self):
        raw = self.write_queue([self.entry(1, "running"), self.entry(2, "queued")])
        before = tree(self.tmp)
        report = doctor.diagnose(self.data)
        self.assertEqual(report["orphans"], [1])
        problem = [p for p in report["problems"] if p["code"] == "doctor.orphans"]
        self.assertEqual(len(problem), 1)
        self.assertEqual(paths.queue_path(self.data).read_bytes(), raw)
        self.assertEqual(tree(self.tmp), before)  # not even a lock file

    def test_live_worker_means_no_orphans(self):
        self.write_queue([self.entry(1, "running")])
        self.hold(paths.worker_lock_path(self.data))
        report = doctor.diagnose(self.data)
        self.assertEqual(report["orphans"], [])
        self.assertNotIn("doctor.orphans", self.codes(report))
        worker = [l for l in report["locks"] if l["name"] == "worker.lock"][0]
        self.assertTrue(worker["held"] and worker["exists"])

    def test_unknown_worker_state_declares_no_orphans(self):
        self.write_queue([self.entry(1, "running")])
        with mock.patch("gvrun.fsutil.held", return_value=None):
            report = doctor.diagnose(self.data)
        self.assertEqual(report["orphans"], [])
        self.assertIn("doctor.lock_unknown", self.codes(report))

    def test_unknown_machine_lock_is_a_problem(self):
        with mock.patch("gvrun.machine_lock.busy", return_value=None):
            report = doctor.diagnose(self.data)
        self.assertIsNone(report["machine"]["busy"])
        self.assertIn("doctor.machine_busy_undetermined", self.codes(report))
        for lang in ("es", "en"):
            text = doctor.render(report, lang)
            self.assertNotIn("doctor.machine_busy_undetermined", text)
            self.assertIn(report["machine"]["path"], text)

    def test_free_machine_lock_is_not_that_problem(self):
        self.assertNotIn("doctor.machine_busy_undetermined", self.codes(doctor.diagnose(self.data)))

    def test_holder_gone_between_the_two_probes_probes_again(self):
        record = {"app": "gimg"}
        cases = (  # busy() answers, holder() answers, expected busy, holder and problems
            ([True, True], [None, None], True, {}, ["doctor.machine_holder_unknown"]),
            ([True, True], [None, record], True, record, []),
            ([True, False], [None], False, None, []),
            ([True, None], [None], None, None, ["doctor.machine_busy_undetermined"]))
        for busy, holder, want_busy, want_holder, codes in cases:
            with self.subTest(busy=busy, holder=holder), \
                    mock.patch("gvrun.machine_lock.busy", side_effect=busy) as probe, \
                    mock.patch("gvrun.machine_lock.holder", side_effect=holder) as read:
                report = doctor.diagnose(self.data)
                self.assertIs(report["machine"]["busy"], want_busy)
                self.assertEqual(report["machine"]["holder"], want_holder)
                self.assertEqual(self.codes(report), codes)
                self.assertEqual((probe.call_count, read.call_count), (len(busy), len(holder)))

    def diagnose_changing_queue(self, change, worker=False):
        """`diagnose` where `change` rewrites the queue while worker.lock is probed; also the number of queue reads."""
        calls = []

        def held(path):
            if path.name != "worker.lock":
                return False
            if not calls:  # the change happens once, between the first probe and the fresh read
                calls.append(path)
                change()
            return worker

        with mock.patch("gvrun.fsutil.held", side_effect=held), \
                mock.patch.object(doctor, "_read_queue", wraps=doctor._read_queue) as read:
            return doctor.diagnose(self.data), read.call_count

    def test_an_entry_finished_before_the_worker_probe_is_not_an_orphan(self):
        self.write_queue([self.entry(1, "running")])
        report, reads = self.diagnose_changing_queue(lambda: self.write_queue([self.entry(1, "done")]))
        self.assertEqual((report["orphans"], report["problems"], reads), ([], [], 2))
        self.assertEqual((report["queue"]["counts"], report["queue"]["running"]), ({"done": 1}, []))

    def test_orphans_are_running_in_both_reads_and_the_queue_is_the_fresh_one(self):
        self.write_queue([self.entry(1, "running"), self.entry(2, "running")])
        report, reads = self.diagnose_changing_queue(lambda: self.write_queue(
            [self.entry(1, "done"), self.entry(2, "running"), self.entry(3, "running")]))
        self.assertEqual((report["orphans"], report["queue"]["running"], reads), ([2], [2, 3], 2))
        self.assertEqual(report["problems"], [{"code": "doctor.orphans", "params": {"count": 1, "ids": "2"}}])

    def test_a_worker_that_starts_before_the_fresh_read_ends_leaves_no_orphans(self):
        self.write_queue([self.entry(1, "running")])
        probes = iter([False, True])
        with mock.patch("gvrun.fsutil.held", side_effect=lambda path: next(probes) if path.name == "worker.lock" else False):
            report = doctor.diagnose(self.data)
        self.assertEqual((report["orphans"], report["locks"][0]["held"], report["problems"]), ([], True, []))

    def test_render_does_not_call_an_unprobed_machine_lock_free(self):
        with mock.patch("gvrun.machine_lock.busy", return_value=None):
            report = doctor.diagnose(self.data)
        for lang, word in (("en", "unknown"), ("es", "desconocido")):
            text = doctor.render(report, lang)
            self.assertIn(word, text.splitlines()[1])
            self.assertNotIn("free" if lang == "en" else "libre", text.splitlines()[1])

    def test_unreadable_or_removed_fresh_read_declares_no_orphans(self):
        qpath = paths.queue_path(self.data)
        for change, exists, codes in ((lambda: qpath.write_text("["), True, ["doctor.queue_unreadable"]),
                                      (qpath.unlink, False, [])):
            self.write_queue([self.entry(1, "running")])
            report, reads = self.diagnose_changing_queue(change)
            self.assertEqual((report["orphans"], self.codes(report), reads), ([], codes, 2))
            self.assertEqual((report["queue"]["exists"], report["queue"]["running"]), (exists, []))
        # no second read when it is not needed
        for entries, worker in (([self.entry(1, "running")], True), ([self.entry(1, "running")], None),
                                ([self.entry(1, "queued")], False), ([{"id": 1}], False)):
            self.write_queue(entries)
            self.assertEqual(self.diagnose_changing_queue(lambda: None, worker)[1], 1, (entries, worker))

    def test_render_shows_the_app_only_when_set(self):
        for lang, line in (("en", "application: "), ("es", "aplicación: ")):
            text = doctor.render(doctor.diagnose(self.data, app="gimg\x1b"), lang)
            self.assertIn("\n" + line + "gimg\\x1b\n", text)
            self.assertNotIn(line, doctor.render(doctor.diagnose(self.data), lang))

    def test_app_lock_held(self):
        self.hold(self.data / "serve.lock")
        report = doctor.diagnose(self.data, app="gimg")
        serve = [l for l in report["locks"] if l["name"] == "serve.lock"][0]
        self.assertTrue(serve["held"])

    def test_corrupt_queue_does_not_raise(self):
        self.data.mkdir()
        paths.queue_path(self.data).write_text("{not json", encoding="utf-8")
        report = doctor.diagnose(self.data)
        self.assertFalse(report["queue"]["readable"])
        self.assertEqual(report["queue"]["error"], "queue.corrupt")
        self.assertIn("doctor.queue_unreadable", self.codes(report))
        self.assertEqual(report["orphans"], [])

    def test_wrong_shape_queue_is_corrupt(self):
        self.data.mkdir()
        paths.queue_path(self.data).write_text(json.dumps({"nextId": 1, "entries": [{"id": 1, "state": "bogus"}]}))
        report = doctor.diagnose(self.data)
        self.assertEqual(report["queue"]["error"], "queue.corrupt")

    def test_no_descriptor_left_and_no_lock_taken(self):
        self.write_queue([self.entry(1, "queued")])
        self.hold(paths.worker_lock_path(self.data))
        before = len(os.listdir("/proc/self/fd"))
        doctor.diagnose(self.data)
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)
        self.assertFalse(machine_lock.busy())

    def test_report_is_json(self):
        self.write_queue([self.entry(1, "running")])
        report = doctor.diagnose(self.data)
        self.assertEqual(json.loads(json.dumps(report)), report)


class RegistryProblemTests(DoctorBase):
    """R12.3: the two registry warnings are problems of `doctor` (the same implementation as `gvrun status`)."""

    def app(self, app, pid, port=None, start=None):
        record = {"schema": "gvrun.app/0", "app": app, "pid": pid, "pidStart": start, "roles": ["server"],
                  "port": port, "data": None, "version": "0", "since": "2026-01-01T00:00:00Z"}
        fsutil.write_json(paths.state_dir() / "apps" / ("%s-%d.json" % (app, pid)), record, mode=0o600)

    def dead_pid(self):
        proc = subprocess.Popen([sys.executable, "-c", "pass"])
        proc.wait()
        return proc.pid

    def sleeper(self):
        proc = self.spawn("import time; print('held', flush=True); time.sleep(60)")
        return proc.pid

    def test_repeated_port_is_a_problem_and_exit_1(self):
        self.app("gimg", self.sleeper(), port=8765)
        self.app("gvoice", self.sleeper(), port=8765)
        report = doctor.diagnose(self.data)
        self.assertEqual(self.codes(report), ["doctor.port_repeated"])
        self.assertEqual(report["problems"][0]["params"]["port"], 8765)
        out = io.StringIO()
        with redirect_stdout(out):
            code = doctor.main(["doctor", "--data", str(self.data), "--lang", "en"])
        self.assertEqual(code, 1)
        self.assertIn("port 8765 is used by two live processes", out.getvalue())

    def test_dead_and_corrupt_records_are_problems_and_nothing_is_removed(self):
        self.app("gimg", self.dead_pid(), start=1)
        junk = paths.state_dir() / "apps" / "junk-1.json"
        junk.write_text("[", encoding="utf-8")
        before = tree(self.state)
        report = doctor.diagnose(self.data)
        self.assertEqual(self.codes(report), ["doctor.dead_record"] * 2)
        self.assertEqual(tree(self.state), before)

    def test_live_records_with_different_ports_are_no_problem(self):
        self.app("gimg", self.sleeper(), port=8765)
        self.app("gvoice", self.sleeper(), port=8766)
        self.assertEqual(doctor.diagnose(self.data)["problems"], [])


class ResourceTests(DoctorBase):
    """R12.4 point 5: `doctor` lists the resources as `gvrun status` does; a broken resources.json is a problem."""

    def run_main(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = doctor.main(["doctor", "--data", str(self.data), *argv])
        return code, out.getvalue()

    def test_resources_are_listed_with_slots_and_shown_in_text(self):
        from gvrun import slots
        with slots.hold("cpu", app="gimg", entry=7):
            report = doctor.diagnose(self.data)
            code, text = self.run_main("--lang", "en")
        self.assertEqual(list(report["resources"]), ["gpu", "cpu"])
        self.assertEqual(report["resources"]["gpu"], {"busy": False, "holder": {}, "capacity": 1, "waits": []})
        self.assertEqual(report["resources"]["cpu"]["slots"][0]["holder"]["app"], "gimg")
        self.assertEqual((code, report["problems"]), (0, []))
        self.assertIn("cpu: 0 of 1 slots free", text)
        self.assertIn("slot 0: held by gimg (entry 7", text)

    def test_a_slot_that_cannot_be_probed_is_a_problem(self):
        path = paths.slot_path("cpu", 0)
        path.parent.mkdir(parents=True)
        os.mkfifo(str(path))
        report = doctor.diagnose(self.data)
        self.assertEqual(report["problems"], [{"code": "doctor.slot_busy_undetermined", "params": {
            "resource": "cpu", "slot": 0, "path": str(path), "count": 1}}])
        code, text = self.run_main("--lang", "en")
        self.assertEqual(code, 1)
        self.assertIn("cannot tell whether anyone holds slot 0 of cpu", text)
        self.assertNotIn("doctor.", self.run_main("--lang", "es")[1])

    def test_a_slot_held_above_the_capacity_is_listed_and_is_not_a_problem(self):
        busy = paths.slot_path("cpu", 1)
        busy.parent.mkdir(parents=True)
        busy.write_bytes(b"")
        fd = os.open(str(busy), os.O_RDWR)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        unknown = paths.slot_path("cpu", 2)
        unknown.write_bytes(b"")
        unknown.chmod(0)
        report = doctor.diagnose(self.data)
        self.assertEqual([s["slot"] for s in report["resources"]["cpu"]["slots"]],
                         [0, 1] if os.geteuid() == 0 else [0, 1, 2])
        self.assertEqual(report["problems"], [])
        text = doctor.render(report, "en")
        self.assertIn("cpu: 1 of 1 slots free", text)
        self.assertIn("slot 1: held (the holder left no record)", text)

    def test_broken_resources_json_is_a_problem_and_gpu_is_still_shown(self):
        self.state.mkdir(parents=True)
        paths.resources_path().write_text("{", encoding="utf-8")
        report = doctor.diagnose(self.data)
        self.assertEqual(list(report["resources"]), ["gpu"])
        self.assertEqual(report["problems"], [{"code": "doctor.bad_resources", "params": {
            "path": str(paths.resources_path()), "field": "json"}}])
        code, text = self.run_main("--lang", "es")
        self.assertEqual(code, 1)
        self.assertIn("no es válido o no se puede leer (json)", text)
        self.assertNotIn("doctor.", text)


class SlotAccessTests(DoctorBase):
    """R13.5: the slots `gvrun hold` cannot open for writing, one problem per resource and code."""

    def setUp(self):
        super().setUp()
        if os.geteuid() == 0:
            self.skipTest("root ignores the permissions")

    def capacity(self, **capacities):
        self.state.mkdir(parents=True, exist_ok=True)
        paths.resources_path().write_text(json.dumps({"schema": "gvrun.resources/0", "capacity": capacities}),
                                          encoding="utf-8")

    def slot(self, index, mode=0o600, resource="cpu"):
        path = paths.slot_path(resource, index)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"")
        path.chmod(mode)
        return path

    def chmod(self, folder, mode):
        folder.chmod(mode)
        self.addCleanup(folder.chmod, 0o700)

    def problem(self, code, path, slot=0, count=1, resource="cpu"):
        return {"code": code, "params": {"resource": resource, "slot": slot, "path": str(path), "count": count}}

    def assert_hold_fails(self, resource="cpu"):
        with self.assertRaises(GvrunError) as cm:
            with slots.hold(resource):
                pass
        self.assertEqual(cm.exception.code, "slots.unavailable")

    def test_a_read_only_slot_is_a_problem(self):
        path = self.slot(0, 0o400)
        before = tree(self.state)
        self.assertEqual(doctor.diagnose(self.data)["problems"], [self.problem("doctor.slot_unwritable", path)])
        self.assertEqual(tree(self.state), before)  # a pure read (D-15)
        for lang, words in (("en", "cannot be opened for writing"), ("es", "no se puede abrir para escribir")):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(doctor.main(["doctor", "--data", str(self.data), "--lang", lang]), 1)
            self.assertIn(words, out.getvalue())
        self.assert_hold_fails()

    def test_a_missing_slot_under_a_read_only_folder_is_a_problem(self):
        self.state.mkdir()
        self.chmod(self.state, 0o500)
        self.assertEqual(doctor.diagnose(self.data)["problems"],
                         [self.problem("doctor.slot_unwritable", paths.slot_path("cpu", 0))])
        self.assertEqual(tree(self.state), [])
        self.assert_hold_fails()

    def test_a_missing_slot_behind_a_dangling_link_is_a_problem(self):
        self.state.mkdir()
        os.symlink(str(self.tmp / "nowhere"), str(paths.slots_dir()))
        self.assertEqual(doctor.diagnose(self.data)["problems"],
                         [self.problem("doctor.slot_unwritable", paths.slot_path("cpu", 0))])
        self.assert_hold_fails()

    def test_a_missing_state_folder_under_a_writable_one_is_no_problem(self):
        self.assertEqual(doctor.diagnose(self.data)["problems"], [])
        self.assertFalse(self.state.exists())

    def test_a_slot_that_cannot_be_probed_is_not_reported_twice(self):
        path = self.slot(0)
        self.chmod(path.parent, 0o600)  # unsearchable
        self.assertEqual(doctor.diagnose(self.data)["problems"],
                         [self.problem("doctor.slot_busy_undetermined", path)])

    def test_a_read_only_slot_above_the_capacity_is_ignored(self):
        self.slot(0)
        self.slot(1, 0o400)
        self.assertEqual(doctor.diagnose(self.data)["problems"], [])

    def test_one_problem_per_resource_and_code_with_the_first_slot_and_the_count(self):
        self.capacity(cpu=4, net=2)
        self.slot(0)
        read_only = self.slot(1, 0o400)
        unreadable = self.slot(2, 0)
        self.slot(3, 0o400)
        other = self.slot(0, 0o400, "net")
        self.slot(1, 0o400, "net")
        self.assertEqual(doctor.diagnose(self.data)["problems"],
                         [self.problem("doctor.slot_unwritable", read_only, 1, 2),
                          self.problem("doctor.slot_busy_undetermined", unreadable, 2, 1),
                          self.problem("doctor.slot_unwritable", other, 0, 2, "net")])

    def test_an_unreadable_slots_folder_is_one_problem(self):
        self.capacity(cpu=64)
        folder = paths.slot_path("cpu", 0).parent
        folder.mkdir(parents=True)
        self.chmod(folder, 0)
        self.assertEqual(doctor.diagnose(self.data)["problems"],
                         [self.problem("doctor.slot_busy_undetermined", paths.slot_path("cpu", 0), 0, 64)])


class TextTests(DoctorBase):
    """R13.5 point 3."""

    def line(self, code, lang, **params):
        return doctor.render({"problems": [{"code": code, "params": params}]}, lang)

    def test_the_causes_of_an_unknown_slot_and_of_bad_resources_are_not_closed(self):
        params = {"resource": "cpu", "slot": 0, "path": "/x", "count": 3}
        for lang, folder, count, unreadable in (
                ("en", "its folder cannot be read", "slots affected: 3", "not valid or cannot be read"),
                ("es", "su carpeta no se puede leer", "plazas afectadas: 3", "no es válido o no se puede leer")):
            text = self.line("doctor.slot_busy_undetermined", lang, **params)
            self.assertIn(folder, text)
            self.assertIn(count, text)
            self.assertIn(unreadable, self.line("doctor.bad_resources", lang, path="/x", field="file"))

    def test_the_help_of_doctor_names_the_resources(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(doctor.main(["--help"]), 0)
        self.assertIn("resources", " ".join(out.getvalue().split()))


class CredentialsTests(DoctorBase):
    def test_json_and_text_never_show_the_credentials_of_the_ollama_url(self):
        for url in ("http://user:s3cret@localhost:1", "http://user:s3cret@example.com:11434",
                    "http://user:s3/cret@localhost:1"):
            for argv in (["--json"], ["--lang", "en"]):
                out = io.StringIO()
                with mock.patch.dict(os.environ, {"GVRUN_OLLAMA_URL": url}), redirect_stdout(out):
                    doctor.main(["doctor", "--data", str(self.data), *argv])
                self.assertIn("http://***@", out.getvalue(), url)
                for secret in ("user:", "s3", "cret"):
                    self.assertNotIn(secret, out.getvalue(), url)


class MainTests(DoctorBase):
    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = doctor.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_exit_0_without_problems(self):
        code, out, _ = self.run_main("doctor", "--data", str(self.data), "--lang", "en")
        self.assertEqual(code, 0)
        self.assertIn("No problems", out)

    def test_exit_1_with_orphans_and_texts_in_both_languages(self):
        self.write_queue([self.entry(1, "running")])
        code, out_en, _ = self.run_main("doctor", "--data", str(self.data), "--lang", "en")
        self.assertEqual(code, 1)
        self.assertIn("orphan", out_en.lower())
        code, out_es, _ = self.run_main("doctor", "--data", str(self.data), "--lang", "es")
        self.assertEqual(code, 1)
        self.assertIn("huérfana", out_es.lower())
        self.assertNotIn("doctor.", out_es)

    def test_gvrun_error_becomes_a_problem_not_a_traceback(self):
        from gvrun.errors import GvrunError
        boom = GvrunError("queue.corrupt", path="/x/queue.json")
        with mock.patch.object(doctor, "diagnose", side_effect=boom):
            code, out, _ = self.run_main("doctor", "--data", str(self.data), "--lang", "en")
            self.assertEqual(code, 1)
            self.assertIn("the queue /x/queue.json is corrupt", out)
            code, out, _ = self.run_main("doctor", "--data", str(self.data), "--json")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["problems"][0]["code"], "doctor.error")

    def test_exit_2_on_bad_usage(self):
        for argv in ([], ["doctor"], ["other", "--data", "x"], ["doctor", "--data", "x", "--bogus"]):
            code, _, err = self.run_main(*argv)
            self.assertEqual(code, 2, argv)
            self.assertIn(": error:", err, argv)

    def test_json_output(self):
        self.write_queue([self.entry(1, "running")])
        code, out, _ = self.run_main("doctor", "--data", str(self.data), "--json")
        self.assertEqual(code, 1)
        report = json.loads(out)
        self.assertEqual(report["orphans"], [1])
        self.assertEqual(out.strip(), json.dumps(report, indent=2, sort_keys=True))

    def test_corrupt_queue_is_a_problem_not_a_traceback(self):
        self.data.mkdir()
        paths.queue_path(self.data).write_text("[", encoding="utf-8")
        code, out, err = self.run_main("doctor", "--data", str(self.data), "--lang", "en")
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", err)
        self.assertIn("queue.json", out)

    def test_a_too_deep_queue_is_a_problem_not_a_traceback(self):
        self.data.mkdir()
        paths.queue_path(self.data).write_text("[" * 100000, encoding="utf-8")
        code, out, err = self.run_main("doctor", "--data", str(self.data), "--json")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["queue"]["error"], "queue.corrupt")

    def test_the_error_path_of_json_has_the_same_keys_as_a_report(self):
        from gvrun.errors import GvrunError
        with mock.patch.object(doctor, "diagnose", side_effect=GvrunError("queue.corrupt", path="/x")):
            code, out, _ = self.run_main("doctor", "--data", str(self.data), "--json")
        report = json.loads(out)
        self.assertEqual(code, 1)
        self.assertEqual(sorted(report), sorted(doctor.diagnose(self.data)))
        self.assertEqual(sorted(report), ["app", "hardware", "locks", "machine", "ollama", "orphans", "problems",
                                          "queue", "resources", "warnings"])
        self.assertEqual((report["machine"], report["queue"], report["locks"]), (None, None, []))
        self.assertEqual((report["ollama"], report["hardware"], report["warnings"]), (None, None, []))

    def test_control_characters_of_the_holder_are_not_printed(self):
        holder = {"app": "gimg\x1b[31m", "entry": "1\n2", "pid": 7, "since": "2026\x1b]0;x\x07"}
        report = {"machine": {"path": "/m", "busy": True, "holder": holder}, "problems": []}
        text = doctor.render(report, "en")
        self.assertNotIn("\x1b", text)
        self.assertNotIn("\x07", text)
        self.assertIn("gimg\\x1b[31m", text)
        self.assertIn("1\\x0a2", text)
        self.assertIn("2026\\x1b]0;x\\x07", text)

    def test_bidi_controls_and_line_separators_are_escaped(self):
        chars = "\u061c\u200e\u200f\u2028\u2029\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069"
        report = {"machine": {"path": "/m", "busy": True, "holder": {"app": chars}}, "problems": []}
        text = doctor.render(report, "en")
        for char in chars:
            self.assertNotIn(char, text)
            self.assertIn("\\u%04x" % ord(char), text)

    def test_paths_are_printable_in_text_and_raw_in_json(self):
        self.data = self.tmp / "d\x1b\u202e"
        self.data.mkdir()
        paths.queue_path(self.data).write_text("[", encoding="utf-8")
        for setup in ("corrupt", "ok", "missing"):
            if setup == "ok":
                self.write_queue([])
            elif setup == "missing":
                paths.queue_path(self.data).unlink()
            _, out, _ = self.run_main("doctor", "--data", str(self.data), "--lang", "en")
            self.assertIn("d\\x1b\\u202e", out, setup)
            self.assertNotIn("\x1b", out, setup)
            self.assertNotIn("\u202e", out, setup)
        _, out, _ = self.run_main("doctor", "--data", str(self.data), "--json")
        self.assertEqual(json.loads(out)["queue"]["path"], str(paths.queue_path(self.data)))

    def test_machine_lock_paths_are_printable(self):
        for busy, holder in ((False, None), (True, {}), (True, {"app": "a"})):
            report = {"machine": {"path": "/m\u202e", "busy": busy, "holder": holder},
                      "problems": [{"code": "doctor.machine_busy_undetermined", "params": {"path": "/p\u2028"}}]}
            text = doctor.render(report, "en")
            self.assertIn("/m\\u202e", text)
            self.assertIn("/p\\u2028", text)
            self.assertNotIn("\u202e", text)

    def test_the_message_of_an_error_is_printable_in_text_and_raw_in_json(self):
        from gvrun.errors import GvrunError
        with mock.patch.object(doctor, "diagnose", side_effect=GvrunError("queue.corrupt", path="/x\x1b\u2029")):
            _, out, _ = self.run_main("doctor", "--data", str(self.data), "--lang", "en")
            self.assertIn("the queue /x\\x1b\\u2029 is corrupt", out)
            self.assertNotIn("\x1b", out)
            _, out, _ = self.run_main("doctor", "--data", str(self.data), "--json")
        self.assertIn("/x\x1b\u2029", json.loads(out)["problems"][0]["params"]["message"])

    def test_lone_surrogates_are_escaped_in_text(self):
        chars = "\ud800\udc80\udcff\udfff"
        report = {"app": chars, "machine": {"path": "/m" + chars, "busy": True, "holder": {"app": chars}},
                  "problems": [{"code": "doctor.error", "params": {"message": chars}}]}
        text = doctor.render(report, "en")
        text.encode("utf-8")
        self.assertEqual(text.count("\\ud800\\udc80\\udcff\\udfff"), 4)

    def test_lone_surrogates_are_json_escapes_and_the_rest_stays_raw(self):
        self.data = self.tmp / "é\udcff"
        code, out, _ = self.run_main("doctor", "--data", str(self.data), "--json")
        self.assertEqual(code, 0)
        out.encode("utf-8")
        self.assertIn("é\\udcff", out)
        self.assertEqual(json.loads(out)["queue"]["path"], str(paths.queue_path(self.data)))

    def test_non_utf8_path_on_a_real_stdout(self):
        data = str(self.tmp) + "/d\udcff"  # the byte 0xff on the command line; nothing needs to exist
        for utf8_mode in ("0", "1"):
            env = dict(os.environ, PYTHONPATH=str(ROOT), LC_ALL="C.UTF-8", PYTHONUTF8=utf8_mode)
            env.pop("PYTHONIOENCODING", None)
            if utf8_mode == "0":
                env["PYTHONIOENCODING"] = "utf-8:strict"
            for flags in (["--lang", "en"], ["--json"]):
                with self.subTest(utf8_mode=utf8_mode, flags=flags):
                    proc = subprocess.run([sys.executable, "-m", "gvrun", "doctor", "--data", data, *flags],
                                          capture_output=True, cwd=str(ROOT), env=env)
                    self.assertEqual((proc.returncode, proc.stderr), (0, b""))
                    out = proc.stdout.decode("utf-8")  # strict: no raw byte was written
                    self.assertIn("d\\udcff", out)
                    if flags == ["--json"]:
                        self.assertEqual(json.loads(out)["queue"]["path"], data + "/queue.json")

    def assert_unusable_queue(self):
        report = doctor.diagnose(self.data)
        queue = report["queue"]
        self.assertEqual((queue["exists"], queue["readable"], queue["error"]), (True, False, "queue.corrupt"))
        self.assertIn("doctor.queue_unreadable", self.codes(report))
        self.assertEqual(report["orphans"], [])
        code, out, err = self.run_main("doctor", "--data", str(self.data), "--lang", "en")
        self.assertEqual((code, err), (1, ""))
        self.assertIn("unreadable or corrupt (queue.corrupt)", out)
        self.assertNotIn("does not exist yet", out)

    def test_a_data_folder_that_is_a_file_is_an_unusable_queue(self):
        self.data.write_text("x")
        self.assert_unusable_queue()

    def test_a_queue_that_is_a_symlink_loop_is_unusable(self):
        self.data.mkdir()
        qpath = paths.queue_path(self.data)
        qpath.symlink_to(qpath)
        self.assert_unusable_queue()
        qpath.unlink()
        qpath.symlink_to(self.tmp / "nowhere")  # a dangling symlink is still no queue
        self.assertFalse(doctor.diagnose(self.data)["queue"]["exists"])

    def test_importing_the_module_does_not_run_the_command(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        proc = subprocess.run([sys.executable, "-c", "import gvrun.__main__"], capture_output=True, text=True,
                              cwd=str(ROOT), env=env)
        self.assertEqual((proc.returncode, proc.stderr), (0, ""))

    def test_python_dash_m(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        proc = subprocess.run([sys.executable, "-m", "gvrun", "doctor", "--data", str(self.data), "--json"],
                              capture_output=True, text=True, cwd=str(ROOT), env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["problems"], [])


class TextPathTests(DoctorBase):
    """R15.2: lines of the text of `doctor`. Both are invariants that already held (no fix)."""

    def test_the_queue_order_the_running_entries_and_the_pause_are_shown(self):
        """Invariant that already held."""
        self.write_queue([self.entry(3, "queued"), self.entry(1, "queued"), self.entry(2, "running")])
        paths.pause_path(self.data).write_text("", encoding="utf-8")
        report = doctor.diagnose(self.data)
        lines = doctor.render(report, "en").splitlines()
        ids = ", ".join(str(i) for i in report["queue"]["queued"])
        for line in (i18n.t("doctor.queue_order", "en", ids=ids), i18n.t("doctor.queue_running", "en", ids="2"),
                     i18n.t("doctor.queue_paused", "en")):
            self.assertIn(line, lines)

    def test_a_hardware_profile_without_gpus_says_so(self):
        """Invariant that already held."""
        report = doctor.diagnose(self.data)
        self.assertNotIn(i18n.t("doctor.hardware_no_gpu", "en"), doctor.render(report, "en").splitlines())
        report["hardware"]["profile"]["gpus"] = []
        self.assertIn(i18n.t("doctor.hardware_no_gpu", "en"), doctor.render(report, "en").splitlines())


class OllamaTests(DoctorBase):
    """R12.5 point 3: Ollama with models and gpu free is a warning, apart from the problems, that never changes the
    exit code (Q-80: a). Ollama is always a fake here."""

    MODELS = [{"name": "llama3", "size": 5}, {"name": "qwen", "size": 7}]
    WARNING = {"code": "doctor.ollama_without_gpu", "params": {"models": "llama3, qwen"}}

    def diagnose(self, url):
        with mock.patch.dict(os.environ, {"GVRUN_OLLAMA_URL": url}):
            return doctor.diagnose(self.data)

    def run_main(self, url, *argv):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"GVRUN_OLLAMA_URL": url}), redirect_stdout(out), \
                redirect_stderr(io.StringIO()):
            code = doctor.main(["doctor", "--data", str(self.data), *argv])
        return code, out.getvalue()

    def take_gpu(self):
        """Hold the gpu lock from another open file description of this process (it conflicts with the probes)."""
        path = paths.machine_lock_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o600)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX)

    def test_models_loaded_and_gpu_free_is_a_warning_not_a_problem(self):
        with FakeOllama(models=self.MODELS) as fake:
            report = self.diagnose(fake.url)
            self.assertEqual(fake.paths(), [("GET", "/api/ps")])  # a pure read: nothing but GET /api/ps
        self.assertEqual((report["warnings"], report["problems"]), ([self.WARNING], []))
        self.assertEqual(report["ollama"], {"url": fake.url, "reachable": True, "loaded": ["llama3", "qwen"]})
        self.assertIs(report["machine"]["busy"], False)
        self.assertIs(report["resources"]["gpu"]["busy"], False)
        self.assertFalse(self.state.exists())

    def test_the_warning_keeps_exit_0_and_is_shown_in_both_languages_and_in_json(self):
        with FakeOllama(models=self.MODELS) as fake:
            code, en = self.run_main(fake.url, "--lang", "en")
            self.assertEqual(code, 0)
            self.assertIn("No problems found.", en)
            self.assertIn("Warnings (they do not change the exit code):", en)
            self.assertIn("Ollama has models loaded (llama3, qwen) and nobody holds gpu", en)
            self.assertIn("reachable, loaded models: llama3, qwen", en)
            code, es = self.run_main(fake.url, "--lang", "es")
            self.assertEqual(code, 0)
            self.assertIn("Ollama tiene modelos cargados (llama3, qwen) y nadie tiene gpu", es)
            self.assertNotIn("doctor.", es)
            code, out = self.run_main(fake.url, "--json")
        self.assertEqual((code, json.loads(out)["warnings"]), (0, [self.WARNING]))

    def test_a_warning_with_a_problem_still_exits_1_for_the_problem(self):
        self.write_queue([self.entry(1, "running")])
        with FakeOllama(models=self.MODELS) as fake:
            code, out = self.run_main(fake.url, "--json")
        report = json.loads(out)
        self.assertEqual((code, self.codes(report), report["warnings"]), (1, ["doctor.orphans"], [self.WARNING]))

    def test_gpu_busy_is_no_warning(self):
        self.take_gpu()
        with FakeOllama(models=self.MODELS) as fake:
            report = self.diagnose(fake.url)
        self.assertEqual((report["machine"]["busy"], report["warnings"]), (True, []))

    def test_gpu_that_cannot_be_probed_is_no_warning(self):
        with FakeOllama(models=self.MODELS) as fake, mock.patch("gvrun.machine_lock.busy", return_value=None):
            report = self.diagnose(fake.url)
        self.assertEqual(report["warnings"], [])
        self.assertEqual(self.codes(report), ["doctor.machine_busy_undetermined"])

    def test_gpu_taken_between_the_two_reads_is_not_reported_and_the_report_agrees(self):
        with FakeOllama(models=self.MODELS, on_ps=lambda count: self.take_gpu()) as fake:
            report = self.diagnose(fake.url)
        self.assertEqual(report["warnings"], [])
        self.assertEqual((report["machine"]["busy"], report["machine"]["holder"]), (True, {}))
        self.assertEqual((report["resources"]["gpu"]["busy"], report["resources"]["gpu"]["holder"]), (True, {}))
        self.assertEqual(self.codes(report), ["doctor.machine_holder_unknown"])

    def test_model_names_are_escaped_in_text_and_raw_in_json(self):
        with FakeOllama(models=[{"name": "evil\x1b]0;x\x07\u2066", "size": 1}]) as fake:
            report = self.diagnose(fake.url)
            code, text = self.run_main(fake.url, "--lang", "en")
        self.assertEqual(report["warnings"][0]["params"]["models"], "evil\x1b]0;x\x07\u2066")
        self.assertEqual(code, 0)
        for raw in ("\x1b", "\x07", "\u2066"):
            self.assertNotIn(raw, text)
        self.assertIn("evil\\x1b]0;x\\x07\\u2066", text)

    def assert_no_warning(self, url, reachable):
        report = self.diagnose(url)
        self.assertEqual((report["ollama"]["reachable"], report["ollama"]["loaded"]), (reachable, []))
        self.assertEqual((report["warnings"], report["problems"]), ([], []))
        code, out = self.run_main(url, "--lang", "en")
        self.assertEqual(code, 0)
        self.assertIn("ollama ", out)
        self.assertNotIn("Warnings", out)

    def test_ollama_down_is_no_warning(self):
        self.assert_no_warning(os.environ["GVRUN_OLLAMA_URL"], False)

    def test_a_huge_answer_is_no_warning(self):
        body = json.dumps({"models": self.MODELS, "pad": "x" * (1024 * 1024)}).encode()
        with FakeOllama(ps_body=body) as fake:
            self.assert_no_warning(fake.url, True)

    def test_an_answer_that_is_not_json_is_no_warning(self):
        for body in (b"\xff<html>not json", b"[" * 100000):
            with self.subTest(body=body[:8]), FakeOllama(ps_body=body) as fake:
                self.assert_no_warning(fake.url, True)

    def test_an_answer_of_wrong_types_is_no_warning(self):
        for body in ([1, 2], {"models": None}, {"models": ["llama3"]}, {"models": [{"name": ["x"], "size": 1}]},
                     {"models": [{"name": "llama3", "size": None}]}):
            with self.subTest(body=body), FakeOllama(ps_body=json.dumps(body).encode()) as fake:
                self.assert_no_warning(fake.url, True)

    def test_a_redirect_is_not_followed_and_is_no_warning(self):
        with FakeOllama(models=self.MODELS) as target, FakeOllama(redirect=target.url) as fake:
            self.assert_no_warning(fake.url, False)
        self.assertEqual(target.requests, [])

    def test_a_server_that_hangs_is_no_warning_within_the_timeout(self):
        from gvrun import status
        with hanging_url() as url, mock.patch.object(status, "TIMEOUT_S", 0.2):
            self.assert_no_warning(url, False)

    def test_a_non_local_url_is_never_asked_and_is_no_warning(self):
        from gvrun import ollama
        with mock.patch.object(ollama, "_request") as request:
            self.assert_no_warning("http://example.com:11434", False)
        request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
