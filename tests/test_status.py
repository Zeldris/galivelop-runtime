"""R12.3: `grun status` (`grun.status/0`, docs/tasks/R12.3.md, DDD §9.2): text and JSON, the live records with their
queue counters, the gpu holder and waits, Ollama, the two warnings, and a pure read. Linux only."""
import io
import json
import os
import socket
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from grun import fsutil, paths, registry, status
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
        self.assertEqual(report["resources"]["gpu"], {"busy": False, "holder": {}, "waits": []})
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
