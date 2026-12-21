"""The suite never reaches the real Ollama: GVRUN_OLLAMA_URL points to a closed local port (tests/isolate.py)."""
import os
import shutil
import socket
import subprocess
import sys
import unittest
import urllib.parse
from pathlib import Path

from tests import isolate  # noqa: F401  under `discover -s tests` this import is what sets the variable

TESTS = Path(__file__).resolve().parent


class IsolationTest(unittest.TestCase):
    def test_url_is_a_closed_local_port(self):
        url = urllib.parse.urlsplit(os.environ.get("GVRUN_OLLAMA_URL", ""))
        self.assertEqual(url.hostname, "127.0.0.1", "GVRUN_OLLAMA_URL is not the closed port of tests/isolate.py")
        with self.assertRaises(ConnectionRefusedError):
            socket.create_connection((url.hostname, url.port), timeout=2).close()

    def test_the_gmod_of_the_path_is_the_fake_one(self):
        self.assertEqual(shutil.which("gmod"), str(isolate.GMOD), "gmod is not the fake one of tests/isolate.py")

    def test_both_entry_points_load_it(self):
        env = {k: v for k, v in os.environ.items() if k != "GVRUN_OLLAMA_URL"}
        env["GVRUN_OLLAMA_URL"] = "http://127.0.0.1:11434"  # the real default must be overridden
        env["PATH"] = os.pathsep.join(p for p in env["PATH"].split(os.pathsep) if p != isolate.GMOD_DIR)
        probe = ("import os, shutil, sys, unittest; unittest.defaultTestLoader.%s; print(os.environ['GVRUN_OLLAMA_URL']); "
                 "print(shutil.which('gmod') == str(sys.modules['tests.isolate'].GMOD))")
        for cwd, call in ((TESTS.parent, "discover('tests', pattern='test_isolation.py')"),
                          (TESTS.parent, "loadTestsFromName('tests.test_paths')")):
            with self.subTest(call=call):
                out = subprocess.run([sys.executable, "-c", probe % call], cwd=cwd, env=env,
                                     capture_output=True, text=True, timeout=60)
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertNotIn(":11434", out.stdout, "an entry point runs the suite against the real Ollama")
                self.assertEqual(out.stdout.split()[-1], "True", "an entry point runs the suite with another gmod")
