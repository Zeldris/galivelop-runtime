"""R13.8: `gvrun.gmod` reads ``gmod detect --json`` and `gvrun doctor` shows it. Every test runs a fake ``gmod``: the
one of the machine is never run (tests/isolate.py)."""
import io
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from gvrun import doctor, gmod
from tests import isolate
from tests.test_quota import without_shipped_table

EXAMPLE = json.loads(isolate.EXAMPLE.read_text(encoding="utf-8"))


class GmodBase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        env = mock.patch.dict(os.environ, {"PATH": str(self.bin)})
        env.start()
        self.addCleanup(env.stop)

    def fake(self, body, mode=0o700):
        """A ``gmod`` that runs the Python `body`."""
        path = self.bin / "gmod"
        path.write_text("#!%s\nimport os, sys, time\n%s\n" % (sys.executable, body), encoding="utf-8")
        path.chmod(mode)
        return path

    def answers(self, raw: bytes):
        return self.fake("sys.stdout.buffer.write(%r)" % raw)

    def unusable(self, code, **params):
        hardware, warnings = gmod.detect()
        self.assertEqual((hardware["found"], hardware["profile"]), (True, None))
        self.assertEqual([w["code"] for w in warnings], ["doctor.gmod_" + code])
        for key, value in params.items():
            self.assertEqual(warnings[0]["params"][key], value)
        return warnings[0]


class DetectTests(GmodBase):
    def test_the_example_is_read_and_asked_with_detect_json(self):
        path = self.fake("assert sys.argv[1:] == ['detect', '--json']\nprint(%r)" % json.dumps(EXAMPLE))
        self.assertEqual(gmod.detect(), ({"found": True, "path": str(path), "profile": EXAMPLE}, []))

    def test_the_suite_uses_the_fake_of_isolate(self):
        with mock.patch.dict(os.environ, {"PATH": isolate.GMOD_DIR + os.pathsep + os.defpath}):
            self.assertEqual(gmod.detect()[0]["profile"], EXAMPLE)

    def test_no_gmod_is_no_warning(self):
        self.assertEqual(gmod.detect(), ({"found": False, "path": None, "profile": None}, []))

    def test_a_file_that_is_not_executable_is_not_in_the_path(self):
        self.fake("", mode=0o600)
        self.assertEqual(gmod.detect()[1], [])
        self.assertFalse(gmod.detect()[0]["found"])

    def test_an_os_error_on_start_is_a_warning(self):
        path = self.bin / "gmod"
        path.write_text("#!/nonexistent/interpreter\n", encoding="utf-8")
        path.chmod(0o700)
        self.unusable("not_run", path=str(path))

    def test_a_status_other_than_0_is_a_warning_even_with_a_good_answer(self):
        for status in (1, 2):
            self.fake("print(%r)\nsys.exit(%d)" % (json.dumps(EXAMPLE), status))
            self.unusable("exit", status=status)

    def test_a_gmod_that_hangs_is_killed_with_its_children(self):
        # hung while writing, and after closing its output
        for number, close in enumerate(("", "os.close(1)\n")):
            with self.subTest(close=close):
                pidfile = self.tmp / ("pids%d" % number)  # the group's leader and its child
                self.addCleanup(self.kill_group, pidfile)
                self.fake("import subprocess\n"
                          "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                          "open(%r, 'w').write('%%d %%d' %% (os.getpid(), p.pid))\n%stime.sleep(60)"
                          % (str(pidfile), close))
                start = time.monotonic()
                with mock.patch.object(gmod, "TIMEOUT_S", 3.0):
                    self.unusable("timeout", seconds=3.0)
                self.assertLess(time.monotonic() - start, 20)
                self.assert_dead(int(pidfile.read_text().split()[1]))

    @staticmethod
    def kill_group(pidfile):
        try:
            os.killpg(int(pidfile.read_text().split()[0]), signal.SIGKILL)
        except (FileNotFoundError, ProcessLookupError, IndexError):  # never started, or nothing left
            pass

    def assert_dead(self, pid):
        for _ in range(100):
            try:
                state = Path("/proc/%d/stat" % pid).read_text().rpartition(")")[2].split()[0]
                if state == "Z":
                    return
                os.kill(pid, 0)
            except (ProcessLookupError, FileNotFoundError):
                return
            time.sleep(0.05)
        os.kill(pid, 9)
        self.fail("the child of gmod is still alive")

    def test_a_huge_answer_is_a_warning(self):
        self.fake("while True:\n    sys.stdout.buffer.write(b' ' * 65536)")
        self.unusable("too_big", bytes=gmod.MAX_BYTES)

    def test_an_answer_that_is_not_a_json_object_is_a_warning(self):
        for name, raw in (("text", b"no"), ("empty", b""), ("not utf-8", b'{"a": "\xff"}'),
                          ("too deep", b"[" * 100000), ("a list", b"[1]"), ("a string", b'"gmod.machine/0"')):
            with self.subTest(name):
                self.answers(raw)
                self.unusable("not_json")

    def answer(self, **changes):
        data = json.loads(json.dumps(EXAMPLE))
        for path, value in changes.items():
            obj, keys = data, path.split("__")
            keys = [int(key) if key.isdigit() else key for key in keys]
            for key in keys[:-1]:
                obj = obj[key]
            if value is KeyError:
                del obj[keys[-1]]
            else:
                obj[keys[-1]] = value
        self.answers(json.dumps(data).encode("utf-8"))

    def test_another_schema_is_named(self):
        self.answer(schema="gmod.machine/1")
        warning = self.unusable("schema", schema="gmod.machine/1", expected="gmod.machine/0")
        for lang in ("en", "es"):
            text = doctor.render({"warnings": [warning]}, lang)
            self.assertIn("gmod.machine/1", text)

    def test_missing_and_mistyped_fields_are_named(self):
        gone = KeyError
        cases = (("schema", gone), ("schema", 0), ("cpu", gone), ("cpu", "x"), ("cpu__model", ""),
                 ("cpu__model", gone), ("cpu__cores", 0), ("cpu__cores", True), ("cpu__threads", None),
                 ("cpu__threads", 1.5), ("ramMiB", gone), ("ramMiB", True), ("ramMiB", 0), ("gpus", gone),
                 ("gpus", None), ("gpus__0", 1), ("gpus__0__name", ""), ("gpus__0__vendor", 1),
                 ("gpus__0__vendor", gone), ("gpus__0__integrated", 1), ("gpus__0__vramMiB", True),
                 ("gpus__0__sharedMemory", None), ("computeApis", gone), ("computeApis", "cpu"),
                 ("computeApis", ["opencl"]), ("computeApis", [{}]), ("os", gone), ("os", "bsd"), ("os", []))
        for path, value in cases:
            with self.subTest(path=path, value=value):
                self.answer(**{path: value})
                field = path.replace("gpus__0", "gpus[0]").replace("__", ".")
                self.unusable("field", field=field)

    def test_nulls_are_allowed(self):
        self.answer(cpu__model=None, cpu__cores=None, ramMiB=None, gpus__0__vendor=None, os=None)
        hardware, warnings = gmod.detect()
        self.assertEqual(warnings, [])
        self.assertIsNone(hardware["profile"]["ramMiB"])
        self.answer(cpu=None, gpus=[], computeApis=[])
        self.assertEqual(gmod.detect()[0]["profile"]["cpu"], None)

    def test_other_fields_are_tolerated_and_left_out(self):
        self.answer(extra=float("nan"), cpu__extra=1, gpus__0__extra=2)
        self.assertEqual(gmod.detect()[0]["profile"], EXAMPLE)


class DoctorHardwareTests(GmodBase):
    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"GALIVELOP_STATE_HOME": str(self.tmp / "state"), "GVOICE_STATE_HOME": "",
                                           "GVRUN_OLLAMA_URL": isolate.URL})
        env.start()
        self.addCleanup(env.stop)
        without_shipped_table(self)

    def run_main(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = doctor.main(["doctor", "--data", str(self.tmp / "data"), *argv])
        return code, out.getvalue()

    def use_example(self):
        self.answers(isolate.EXAMPLE.read_bytes())

    def test_the_profile_is_in_json_and_in_both_languages(self):
        self.use_example()
        code, out = self.run_main("--json")
        report = json.loads(out)
        self.assertEqual((code, report["hardware"]["profile"], report["warnings"]), (0, EXAMPLE, []))
        en = self.run_main("--lang", "en")[1]
        self.assertIn("hardware (gmod): system linux, RAM 14798 MiB, compute vulkan, cpu", en)
        self.assertIn("cpu: AMD Custom APU 0405, cores 4, threads 8", en)
        self.assertIn("gpu: AMD 163f (vendor AMD, integrated, VRAM ? MiB, shared memory)", en)
        es = self.run_main("--lang", "es")[1]
        self.assertIn("gpu: AMD 163f (fabricante AMD, integrada, VRAM ? MiB, memoria compartida)", es)

    def test_no_gmod_is_said_without_problem_or_warning(self):
        for lang, line in (("en", "hardware: gmod is not in the PATH"), ("es", "equipo: gmod no está en el PATH")):
            code, out = self.run_main("--lang", lang)
            self.assertEqual(code, 0)
            self.assertIn(line, out)
        report = doctor.diagnose(self.tmp / "data")
        self.assertEqual((report["problems"], report["warnings"]), ([], []))

    def test_a_failing_gmod_is_a_warning_with_exit_0(self):
        self.fake("sys.exit(1)")
        code, out = self.run_main("--lang", "en")
        self.assertEqual(code, 0)
        self.assertIn("hardware: unknown, gmod cannot be used", out)
        self.assertIn("gmod detect --json ended with status 1", out)

    def test_values_of_gmod_are_printable_in_text(self):
        data = dict(EXAMPLE, cpu=None, gpus=[dict(EXAMPLE["gpus"][0], name="a\x1b\ud800")])
        self.answers(json.dumps(data).encode("utf-8"))
        text = self.run_main("--lang", "en")[1]
        self.assertIn("gpu: a\\x1b\\ud800", text)
        self.assertIn("cpu: unknown", text)


class ClosedOutputTests(GmodBase):
    def test_a_gmod_that_closes_its_output_and_does_not_end_is_a_timeout_and_is_killed(self):
        """R15.2, invariant that already held (not a fix): after the end of the output, the wait for the status has
        the same deadline. A shell and no child, so nothing else keeps the pipe open."""
        pidfile = self.tmp / "pid"
        path = self.bin / "gmod"
        path.write_text("#!/bin/sh\necho $$ > %s\nexec >&-\nexec /bin/sleep 60\n" % shlex.quote(str(pidfile)),
                        encoding="utf-8")
        path.chmod(0o700)
        expired = []
        real = subprocess.Popen.wait

        def wait(proc, timeout=None):
            try:
                return real(proc, timeout)
            except subprocess.TimeoutExpired:
                expired.append(proc.pid)
                raise

        with mock.patch.object(gmod, "TIMEOUT_S", 3.0), mock.patch.object(subprocess.Popen, "wait", wait):
            self.unusable("timeout", seconds=3.0)
        pid = int(pidfile.read_text())
        self.assertEqual(expired, [pid])  # the deadline was met in the wait, not while reading
        with self.assertRaises(ProcessLookupError):  # killed and reaped
            os.kill(pid, 0)


if __name__ == "__main__":
    unittest.main()
