"""R12.3: `grun status` (`grun.status/0`, docs/tasks/R12.3.md, DDD §9.2): text and JSON, the live records with their
queue counters, the gpu holder and waits, Ollama, the two warnings, and a pure read. Linux only."""
import io
import fcntl
import json
import os
import socket
import threading
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from grun import doctor, fsutil, paths, registry, slots, status
from tests import jsonschema_lite as js
from tests.fake_ollama import FakeOllama
from tests.test_machine_lock import ROOT
from tests.test_registry import RegistryBase

SCHEMA = json.loads((ROOT / "schemas" / "grun.status.0.json").read_text(encoding="utf-8"))


def closed_url() -> str:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return "http://127.0.0.1:%d" % s.getsockname()[1]


class StatusBase(RegistryBase):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"GRUN_OLLAMA_URL": closed_url()})
        env.start()
        self.addCleanup(env.stop)

    def app(self, app, pid, port=None, data=None, start=None):
        if start is None:
            start = registry.pid_start(pid)
        record = {"schema": "grun.app/0", "app": app, "pid": pid, "pidStart": start, "roles": ["server"],
                  "port": port, "data": data, "version": "0", "since": "2026-01-01T00:00:00Z"}
        fsutil.write_json(paths.state_dir() / "apps" / ("%s-%d.json" % (app, pid)), record, mode=0o600)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = status.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def codes(self, report):
        return [w["code"] for w in report["warnings"]]


class CollectTests(StatusBase):
    def test_empty_machine_is_valid_and_has_no_warnings(self):
        report = status.collect()
        self.assertEqual(js.errors(report, SCHEMA, SCHEMA), [])
        self.assertEqual(report["resources"]["gpu"], {"busy": False, "holder": {}, "capacity": 1, "waits": []})
        self.assertEqual((report["apps"], report["warnings"]), ([], []))

    def test_collect_is_a_pure_read(self):
        status.collect()
        self.assertFalse((self.tmp / "state").exists())
        pid = self.live_pid()
        self.app("gimg", pid)
        before = sorted(str(p) for p in (self.tmp / "state").rglob("*"))
        status.collect()
        self.assertEqual(sorted(str(p) for p in (self.tmp / "state").rglob("*")), before)

    def test_live_record_with_queue_counters(self):
        data = self.tmp / "data"
        data.mkdir()
        entries = [{"id": i, "state": s} for i, s in enumerate(["queued", "queued", "done"], 1)]
        paths.queue_path(data).write_text(json.dumps({"nextId": 4, "entries": entries}), encoding="utf-8")
        pid = self.live_pid()
        self.app("gimg", pid, port=8765, data=str(data))
        report = status.collect()
        self.assertEqual(js.errors(report, SCHEMA, SCHEMA), [])
        (app,) = report["apps"]
        self.assertEqual((app["app"], app["pid"], app["port"]), ("gimg", pid, 8765))
        self.assertEqual(app["queue"]["counts"], {"queued": 2, "done": 1})
        self.assertEqual(report["warnings"], [])

    def test_gpu_holder_and_live_waits(self):
        proc = self.holder()
        pid = self.live_pid()
        fsutil.write_json(paths.state_dir() / "waiting" / ("%d-gpu.json" % pid), {
            "schema": "grun.wait/0", "app": "gvoice", "pid": pid, "pidStart": registry.pid_start(pid),
            "resource": "gpu", "entry": 3, "since": "2026-01-01T00:00:00Z"}, mode=0o600)
        report = status.collect()
        self.assertEqual(js.errors(report, SCHEMA, SCHEMA), [])
        self.assertTrue(report["resources"]["gpu"]["busy"])
        self.assertEqual([w["pid"] for w in report["resources"]["gpu"]["waits"]], [pid])
        self.assertNotIn(proc.pid, [w["pid"] for w in report["resources"]["gpu"]["waits"]])

    def test_repeated_port_of_two_processes(self):
        self.app("gimg", self.live_pid(), port=8765)
        self.app("gvoice", self.live_pid(), port=8765)
        report = status.collect()
        self.assertEqual(self.codes(report), ["status.port_repeated"])
        self.assertEqual(report["warnings"][0]["params"]["port"], 8765)
        self.assertEqual(js.errors(report, SCHEMA, SCHEMA), [])

    def test_same_port_in_the_same_process_or_different_ports_is_fine(self):
        pid = self.live_pid()
        self.app("gimg", pid, port=8765)
        self.app("gvoice", pid, port=8765)
        self.app("other", self.live_pid(), port=8766)
        self.app("noport", self.live_pid(), port=None)
        self.app("noport2", self.live_pid(), port=None)
        self.assertEqual(status.collect()["warnings"], [])

    def test_dead_port_owner_is_not_a_repeat_but_a_dead_record(self):
        self.app("gimg", self.live_pid(), port=8765)
        self.app("gvoice", self.dead_pid(), port=8765, start=1)
        report = status.collect()
        self.assertEqual(self.codes(report), ["status.dead_record"])
        self.assertEqual([a["app"] for a in report["apps"]], ["gimg"])

    def test_dead_record_from_a_dead_pid_a_dead_wait_and_a_corrupt_file(self):
        dead = self.dead_pid()
        self.app("gimg", dead, start=1)
        fsutil.write_json(paths.state_dir() / "waiting" / ("%d-gpu.json" % dead), {
            "schema": "grun.wait/0", "app": "gimg", "pid": dead, "pidStart": 1, "resource": "gpu", "entry": 1,
            "since": "2026-01-01T00:00:00Z"}, mode=0o600)
        (paths.state_dir() / "apps" / "junk-1.json").write_text("[", encoding="utf-8")
        report = status.collect()
        self.assertEqual(self.codes(report), ["status.dead_record"] * 3)
        kinds = sorted(w["params"]["kind"] for w in report["warnings"])
        self.assertEqual(kinds, ["app", "corrupt", "wait"])
        self.assertEqual((report["apps"], report["resources"]["gpu"]["waits"]), ([], []))
        self.assertEqual(js.errors(report, SCHEMA, SCHEMA), [])

    def test_ollama_down_is_not_an_exception(self):
        o = status.collect()["ollama"]
        self.assertFalse(o["reachable"])
        self.assertEqual(o["loaded"], [])

    def test_ollama_up_lists_loaded_models(self):
        with FakeOllama(models=[{"name": "llama3", "size": 5}]) as fake:
            with mock.patch.dict(os.environ, {"GRUN_OLLAMA_URL": fake.url}):
                o = status.collect()["ollama"]
        self.assertEqual((o["reachable"], o["loaded"]), (True, ["llama3"]))

    def test_a_non_local_ollama_url_is_not_asked(self):
        with mock.patch.dict(os.environ, {"GRUN_OLLAMA_URL": "http://example.com:11434"}):
            with mock.patch.object(status.ollama, "_request") as request:
                o = status.collect()["ollama"]
        self.assertFalse(o["reachable"])
        request.assert_not_called()


class HostileTests(StatusBase):
    """Records that anyone can write: nothing raises, the JSON keeps the schema, the bad value goes or is null."""

    def good(self, **change):
        record = {"schema": "grun.app/0", "app": "gimg", "pid": self.live_pid(), "pidStart": None, "roles": ["server"],
                  "port": 8765, "data": None, "version": "0", "since": "2026-01-01T00:00:00Z"}
        record.update(change)
        return record

    def put(self, folder, name, content):
        path = paths.state_dir() / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else json.dumps(content).encode("utf-8"))

    def everything(self):
        """collect, render, --json and doctor, all of which must run; returns the report."""
        report = status.collect()
        self.assertEqual(js.errors(report, SCHEMA, SCHEMA), [])
        status.render(report, "en")
        code, out, _ = self.run_main("--json")
        self.assertEqual(code, 0)
        self.assertEqual(js.errors(json.loads(out), SCHEMA, SCHEMA), [])
        doctor.diagnose(self.tmp / "data")
        doctor.render(doctor.diagnose(self.tmp / "data"), "en")
        return report

    def test_hostile_app_records(self):
        huge = 10 ** 20
        cases = [{"pid": huge}, {"pid": -5}, {"pid": True}, {"pid": "7"}, {"pid": [1]}, {"port": "80"},
                 {"port": True}, {"port": 10 ** 22}, {"port": 0}, {"port": 70000}, {"roles": "server"},
                 {"roles": [{"a": 1}, "worker", 3]}, {"data": "rel/path"}, {"data": "/x\x00y"}, {"data": 5},
                 {"app": {"a": 1}}, {"app": None}, {"since": {"a": 1}}, {"pidStart": "x"}]
        for i, change in enumerate(cases):
            self.put("apps", "h%d-1.json" % i, self.good(**change))
        report = self.everything()
        for a in report["apps"]:
            self.assertIsInstance(a["app"], str)
            self.assertTrue(a["port"] is None or 1 <= a["port"] <= 65535)
            self.assertTrue(a["data"] is None or a["data"].startswith("/"))

    def test_out_of_range_ports_do_not_count_as_repeated(self):
        for i, port in enumerate((0, 70000, 10 ** 22, True)):
            self.put("apps", "p%d-1.json" % i, self.good(app="p%d" % i, port=port))
            self.put("apps", "q%d-1.json" % i, self.good(app="q%d" % i, port=port))
        self.assertNotIn("status.port_repeated", self.codes(self.everything()))

    def test_hostile_waits(self):
        pid = self.live_pid()
        wait = {"schema": "grun.wait/0", "app": "a", "pid": pid, "pidStart": None, "resource": "gpu", "entry": 1,
                "since": "2026-01-01T00:00:00Z"}
        for i, change in enumerate([{"pid": 10 ** 20}, {"app": {"a": 1}}, {"entry": {"a": 1}}, {"entry": 10 ** 30},
                                    {"since": [1]}, {"resource": ["gpu"]}, {"pid": "x"}]):
            self.put("waiting", "%d-gpu%d.json" % (i, i), dict(wait, **change))
        report = self.everything()
        for w in report["resources"]["gpu"]["waits"]:
            self.assertTrue(w["entry"] is None or isinstance(w["entry"], (str, int)))

    def test_not_utf8_and_huge_and_fifo_files_are_corrupt_records(self):
        self.put("apps", "bin-1.json", b"\xff\xfe\x00")
        self.put("apps", "big-1.json", b'{"a": "' + b"x" * (registry.MAX_BYTES + 10) + b'"}')
        os.mkfifo(str(paths.state_dir() / "apps" / "fifo-1.json"))
        report = self.everything()
        self.assertEqual(self.codes(report), ["status.dead_record"] * 3)
        self.assertEqual({w["params"]["kind"] for w in report["warnings"]}, {"corrupt"})
        self.assertEqual(sorted(p["code"] for p in doctor.diagnose(self.tmp / "data")["problems"]),
                         ["doctor.dead_record"] * 3)

    def test_huge_pid_alive_is_false_not_an_exception(self):
        self.assertFalse(registry.alive(10 ** 20, None))
        self.assertFalse(registry.alive(2 ** 70, 5))


class ResourceTests(StatusBase):
    """R12.4 point 5: `resources` lists gpu (with `capacity`) and every known resource with its slots and waits."""

    def resources_json(self, text):
        path = paths.resources_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def lock_slot(self, resource, index, content=b""):
        """Hold slot `index` of `resource` from another open file (flock is per open file), with `content`."""
        path = paths.slot_path(resource, index)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        fd = os.open(str(path), os.O_RDWR)
        self.addCleanup(os.close, fd)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def record(self, index, **extra):
        return json.dumps(dict({"schema": "grun.slot/1", "app": "gimg", "pid": os.getpid(), "pidStart": None,
                                "entry": 4, "since": "2026-01-01T00:00:00Z", "resource": "cpu", "slot": index},
                               **extra)).encode("utf-8")

    def wait_for(self, resource):
        pid = self.live_pid()
        fsutil.write_json(paths.state_dir() / "waiting" / ("%d-%s.json" % (pid, resource)), {
            "schema": "grun.wait/0", "app": "gvoice", "pid": pid, "pidStart": registry.pid_start(pid),
            "resource": resource, "entry": 3, "since": "2026-01-01T00:00:00Z"}, mode=0o600)
        return pid

    def collect(self):
        """`status.collect` in a thread with a deadline: a hostile file must never hang it."""
        out = []
        t = threading.Thread(target=lambda: out.append(status.collect()), daemon=True)
        t.start()
        t.join(10)
        self.assertFalse(t.is_alive(), "collect hung")
        report = out[0]
        self.assertEqual(js.errors(report, SCHEMA, SCHEMA), [])
        for name, res in report["resources"].items():
            if name != "gpu":
                self.assertEqual(js.errors(res, SCHEMA["$defs"]["resource"], SCHEMA), [], name)
        return report

    def tree(self):
        return sorted(str(p) for p in self.tmp.rglob("*"))

    def test_empty_state_lists_cpu_and_creates_nothing(self):
        report = self.collect()
        self.assertEqual(list(report["resources"]), ["gpu", "cpu"])
        self.assertEqual(report["resources"]["cpu"], {"capacity": 1, "waits": [],
                                                      "slots": [{"slot": 0, "busy": False, "holder": None}]})
        self.assertFalse((self.tmp / "state").exists())

    def test_known_resources_with_slots_holders_and_waits_in_the_fixed_order(self):
        self.resources_json('{"schema": "grun.resources/0", "capacity": {"net": 1, "cpu": 2}}')
        pid = self.wait_for("cpu")
        with slots.hold("cpu", app="gimg", entry="e1"):
            before = self.tree()
            report = self.collect()
            self.assertEqual(self.tree(), before)
        self.assertEqual(list(report["resources"]), ["gpu", "cpu", "net"])
        self.assertEqual(report["resources"]["gpu"]["capacity"], 1)
        cpu = report["resources"]["cpu"]
        self.assertEqual(cpu["capacity"], 2)
        self.assertEqual([(s["slot"], s["busy"]) for s in cpu["slots"]], [(0, True), (1, False)])
        self.assertEqual((cpu["slots"][0]["holder"]["app"], cpu["slots"][0]["holder"]["entry"]), ("gimg", "e1"))
        self.assertEqual([(w["pid"], w["resource"]) for w in cpu["waits"]], [(pid, "cpu")])
        self.assertEqual(report["resources"]["gpu"]["waits"], [])
        self.assertEqual(report["resources"]["net"]["capacity"], 1)
        text = status.render(report, "en")
        self.assertIn("cpu: 1 of 2 slots free", text)
        self.assertIn("slot 0: held by gimg (entry e1", text)
        self.assertIn("waiting for cpu: gvoice", text)
        self.assertIn("cpu: 1 de 2 plazas libres", status.render(report, "es"))

    def test_broken_resources_json_is_a_warning_and_gpu_is_still_shown(self):
        self.resources_json('{"schema": "grun.resources/0", "capacity": {"cpu": 0}}')
        report = self.collect()
        self.assertEqual(list(report["resources"]), ["gpu"])
        self.assertEqual(report["resources"]["gpu"]["busy"], False)
        self.assertEqual(report["warnings"], [{"code": "status.bad_resources", "params": {
            "path": str(paths.resources_path()), "field": "capacity.cpu"}}])
        self.assertIn("is not valid (capacity.cpu)", status.render(report, "en"))
        self.assertIn("gpu: free", status.render(report, "en"))

    def test_a_symlink_as_slot_is_unknown(self):
        paths.slot_path("cpu", 0).parent.mkdir(parents=True)
        os.symlink(str(self.tmp / "elsewhere"), str(paths.slot_path("cpu", 0)))
        slot = self.collect()["resources"]["cpu"]["slots"][0]
        self.assertEqual((slot["busy"], slot["holder"]), (None, None))
        self.assertFalse((self.tmp / "elsewhere").exists())

    def test_a_fifo_as_slot_is_unknown_and_does_not_hang(self):
        paths.slot_path("cpu", 0).parent.mkdir(parents=True)
        os.mkfifo(str(paths.slot_path("cpu", 0)))
        report = self.collect()
        self.assertEqual(report["resources"]["cpu"]["slots"][0]["busy"], None)
        self.assertIn("slot 0: state unknown", status.render(report, "en"))

    def test_a_directory_as_slot_is_unknown(self):
        paths.slot_path("cpu", 0).mkdir(parents=True)
        self.assertEqual(self.collect()["resources"]["cpu"]["slots"][0]["busy"], None)

    def test_an_unreadable_slots_folder_is_unknown(self):
        if os.geteuid() == 0:
            self.skipTest("root reads any folder")
        paths.slot_path("cpu", 0).parent.mkdir(parents=True)
        paths.slot_path("cpu", 0).parent.chmod(0)
        self.addCleanup(paths.slot_path("cpu", 0).parent.chmod, 0o700)
        self.assertEqual(self.collect()["resources"]["cpu"]["slots"][0]["busy"], None)

    def test_a_corrupt_holder_is_held_without_record(self):
        self.lock_slot("cpu", 0, b"\xff{not json")
        report = self.collect()
        self.assertEqual(report["resources"]["cpu"]["slots"][0], {"slot": 0, "busy": True, "holder": {}})
        self.assertIn("slot 0: held (the holder left no record)", status.render(report, "en"))

    def test_a_huge_holder_is_held_without_record(self):
        self.lock_slot("cpu", 0, self.record(0) + b" " * (slots.MAX_HOLDER_BYTES + 1))
        self.assertEqual(self.collect()["resources"]["cpu"]["slots"][0]["holder"], {})

    def test_text_escapes_what_the_holder_wrote(self):
        self.lock_slot("cpu", 0, self.record(0, app="g‮img\x9b", entry="e "))
        report = self.collect()
        self.assertEqual(report["resources"]["cpu"]["slots"][0]["holder"]["app"], "g‮img\x9b")
        text = status.render(report, "en")
        for bad in ("‮", "\x9b", " "):
            self.assertNotIn(bad, text)
        self.assertIn("g\\u202eimg\\x9b", text)

    def over(self, report):
        return [w for w in report["warnings"] if w["code"] == "status.slot_over_capacity"]

    def test_a_slot_held_above_a_lowered_capacity_is_listed_with_a_warning(self):
        self.lock_slot("cpu", 1, self.record(1))  # capacity 2 before, 1 now: its holder keeps slot 1 (Q-75, Q-77)
        before = self.tree()
        report = self.collect()
        self.assertEqual(self.tree(), before)
        cpu = report["resources"]["cpu"]
        self.assertEqual([(s["slot"], s["busy"]) for s in cpu["slots"]], [(0, False), (1, True)])
        self.assertEqual((cpu["slots"][1]["holder"]["app"], cpu["slots"][1]["holder"]["slot"]), ("gimg", 1))
        self.assertEqual(self.over(report), [{"code": "status.slot_over_capacity",
                                              "params": {"resource": "cpu", "slot": 1, "capacity": 1}}])
        text = status.render(report, "en")
        self.assertIn("cpu: 1 of 1 slots free", text)
        self.assertIn("slot 1: held by gimg (entry 4", text)
        self.assertIn("slot 1 of cpu is still held above its capacity 1", text)
        self.assertIn("la plaza 1 de cpu sigue ocupada por encima de su capacidad 1", status.render(report, "es"))

    def test_a_busy_high_slot_does_not_change_the_free_count(self):
        self.resources_json('{"schema": "grun.resources/0", "capacity": {"cpu": 2}}')
        self.lock_slot("cpu", 0, self.record(0))
        self.lock_slot("cpu", 5, self.record(5))
        report = self.collect()
        self.assertEqual([s["slot"] for s in report["resources"]["cpu"]["slots"]], [0, 1, 5])
        self.assertIn("cpu: 1 of 2 slots free", status.render(report, "en"))

    def test_a_released_high_slot_is_not_listed(self):
        path = paths.slot_path("cpu", 1)
        path.parent.mkdir(parents=True)
        path.write_bytes(self.record(1))  # left behind by a holder that let go: free
        self.lock_slot("cpu", 2, self.record(2))
        report = self.collect()
        self.assertEqual([s["slot"] for s in report["resources"]["cpu"]["slots"]], [0, 2])
        self.assertEqual([w["params"]["slot"] for w in self.over(report)], [2])

    def test_a_corrupt_holder_above_the_capacity_is_held_without_record(self):
        self.lock_slot("cpu", 2, b"\xff{not json")
        report = self.collect()
        self.assertEqual(report["resources"]["cpu"]["slots"][1], {"slot": 2, "busy": True, "holder": {}})
        self.assertEqual(len(self.over(report)), 1)
        self.assertIn("slot 2: held (the holder left no record)", status.render(report, "en"))

    def test_text_escapes_the_holder_of_a_high_slot(self):
        self.lock_slot("cpu", 1, self.record(1, app="g\u202eimg\x9b"))
        text = status.render(self.collect(), "en")
        self.assertNotIn("\u202e", text)
        self.assertIn("g\\u202eimg\\x9b", text)

    def test_links_fifos_and_folders_above_the_capacity_are_left_out(self):
        folder = paths.slot_path("cpu", 0).parent
        folder.mkdir(parents=True)
        os.symlink(str(self.tmp / "elsewhere"), str(paths.slot_path("cpu", 1)))
        os.mkfifo(str(paths.slot_path("cpu", 2)))
        paths.slot_path("cpu", 3).mkdir()
        self.lock_slot("cpu", 4, self.record(4))
        report = self.collect()
        self.assertEqual([(s["slot"], s["busy"]) for s in report["resources"]["cpu"]["slots"]], [(0, False), (4, True)])
        self.assertEqual([w["params"]["slot"] for w in self.over(report)], [4])
        self.assertFalse((self.tmp / "elsewhere").exists())

    def test_names_that_are_not_a_canonical_index_below_64_are_ignored(self):
        for name in ("01.lock", "x.lock", "1.lock.bak", "-1.lock", "64.lock", "%d.lock" % 10 ** 30):
            path = paths.slot_path("cpu", 0).parent / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"")
            fd = os.open(str(path), os.O_RDWR)
            self.addCleanup(os.close, fd)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.lock_slot("cpu", 1, self.record(1))
        report = self.collect()
        self.assertEqual([s["slot"] for s in report["resources"]["cpu"]["slots"]], [0, 1])
        self.assertEqual([w["params"]["slot"] for w in self.over(report)], [1])

    def test_a_high_regular_slot_that_cannot_be_probed_is_unknown_without_warning(self):
        if os.geteuid() == 0:
            self.skipTest("root opens any file")
        path = paths.slot_path("cpu", 1)
        path.parent.mkdir(parents=True)
        path.write_bytes(b"")
        path.chmod(0)
        report = self.collect()
        self.assertEqual(report["resources"]["cpu"]["slots"][1], {"slot": 1, "busy": None, "holder": None})
        self.assertEqual(self.over(report), [])
        self.assertIn("slot 1: state unknown", status.render(report, "en"))

    def test_a_wait_for_an_unknown_resource_is_not_listed(self):
        self.wait_for("net")
        report = self.collect()
        self.assertEqual(list(report["resources"]), ["gpu", "cpu"])
        self.assertEqual(report["resources"]["cpu"]["waits"] + report["resources"]["gpu"]["waits"], [])


class MainTests(StatusBase):
    def test_text_in_both_languages(self):
        self.app("gimg", self.live_pid(), port=8765)
        self.app("gvoice", self.live_pid(), port=8765)
        code, en, _ = self.run_main("--lang", "en")
        self.assertEqual(code, 0)
        self.assertIn("grun status", en)
        self.assertIn("gpu: free", en)
        self.assertIn("port 8765 is used by two live processes", en)
        self.assertIn("not reachable", en)
        code, es, _ = self.run_main("--lang", "es")
        self.assertEqual(code, 0)
        self.assertIn("gpu: libre", es)
        self.assertIn("el puerto 8765", es)
        self.assertNotIn("status.", es)

    def test_json_is_the_report_and_valid(self):
        code, out, _ = self.run_main("--json")
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertEqual(js.errors(report, SCHEMA, SCHEMA), [])
        self.assertEqual(out.strip(), json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))

    def test_control_characters_are_not_printed(self):
        self.app("gimg\x1b[31m", self.live_pid())
        report = status.collect()
        self.assertIn("\x1b", report["apps"][0]["app"])
        self.assertNotIn("\x1b", status.render(report, "en"))

    def test_exit_2_on_bad_usage(self):
        for argv in (["--bogus"], ["extra"], ["--data", "x"]):
            code, _, err = self.run_main(*argv)
            self.assertEqual(code, 2, argv)
            self.assertIn(": error:", err, argv)

    def test_main_creates_nothing(self):
        self.run_main("--lang", "en")
        self.assertFalse((self.tmp / "state").exists())


if __name__ == "__main__":
    unittest.main()
