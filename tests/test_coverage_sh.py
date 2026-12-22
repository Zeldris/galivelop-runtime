"""The decisions of tests/coverage.sh (R15.2), with a fake ``coverage`` package first in PYTHONPATH: neither the real
suite nor the real coverage runs, so this works where coverage is not installed."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tests" / "coverage.sh"

FAKE_MAIN = '''
import os, sys
command = sys.argv[1]
with open(os.environ["FAKE_CALLS"], "a") as f:
    f.write("%s %s\\n" % (command, os.environ["COVERAGE_FILE"]))
if command == "run":
    print("FAKE SUITE OUTPUT")
if command == "json" and "FAKE_JSON" in os.environ:
    with open(sys.argv[sys.argv.index("-o") + 1], "w") as f:
        f.write(os.environ["FAKE_JSON"])
sys.exit(1 if command in os.environ.get("FAKE_FAIL", "").split() else 0)
'''


def totals(covered, statements):
    # percent_covered (lines and branches) is deliberately misleading: only the lines count.
    return json.dumps({"totals": {"covered_lines": covered, "num_statements": statements, "percent_covered": 99.0}})


class CoverageScriptTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.calls = self.tmp / "calls"
        self.log = self.tmp / "log"
        self.fake("version_info = (7, 10, 0)\n")

    def fake(self, init):
        package = self.tmp / "fake" / "coverage"
        package.mkdir(parents=True, exist_ok=True)
        (package / "__init__.py").write_text(init, encoding="utf-8")
        (package / "__main__.py").write_text(FAKE_MAIN, encoding="utf-8")

    def run_script(self, report=None, fail=""):
        # No COVERAGE_* of an outer measured run: its startup hook would import the fake.
        env = {k: v for k, v in os.environ.items() if not k.startswith(("COVERAGE_", "FAKE_"))}
        env.update(PYTHON=sys.executable, PYTHONPATH=str(self.tmp / "fake"), PYTHONDONTWRITEBYTECODE="1",
                   TMPDIR=str(self.tmp), COVERAGE_LOG=str(self.log), FAKE_CALLS=str(self.calls), FAKE_FAIL=fail)
        if report is not None:
            env["FAKE_JSON"] = report
        return subprocess.run(["bash", str(SCRIPT)], cwd=self.tmp, env=env, capture_output=True, text=True,
                              timeout=60)

    def commands(self):
        return [line.split()[0] for line in self.calls.read_text().splitlines()]

    def test_at_and_above_the_minimum_pass(self):
        for covered, percent in ((900, "90.00 %"), (965, "96.50 %")):
            with self.subTest(covered=covered):
                self.calls.unlink(missing_ok=True)
                out = self.run_script(totals(covered, 1000))
                self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
                self.assertIn("line coverage %s" % percent, out.stdout)
                self.assertEqual(self.commands(), ["run", "combine", "report", "json"])

    def test_below_the_minimum_fails_and_is_not_rounded_up(self):
        out = self.run_script(totals(89999, 100000))
        self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
        self.assertIn("89.99 % (89999 of 100000 lines) is below the minimum of 90 %", out.stdout)

    def test_the_whole_output_goes_to_the_log_and_the_data_stays_out_of_the_tree(self):
        out = self.run_script(totals(95, 100))
        self.assertIn(str(self.log), out.stdout)
        log = self.log.read_text()
        self.assertIn("FAKE SUITE OUTPUT", log)
        self.assertIn("line coverage 95.00 %", log)
        data = Path(self.calls.read_text().split()[1])
        self.assertEqual(data.parent.parent, self.tmp, "COVERAGE_FILE is not in a temporary directory")
        self.assertFalse(data.parent.exists(), "the data directory was not removed")

    def test_a_failing_step_fails_even_with_enough_coverage(self):
        for step, message in (("run", "the tests FAILED"), ("combine", "'coverage combine' FAILED"),
                              ("report", "'coverage report' FAILED"), ("json", "'coverage json' FAILED")):
            with self.subTest(step=step):
                out = self.run_script(totals(100, 100), fail=step)
                self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
                self.assertIn(message, out.stdout)

    def test_a_missing_or_unreadable_report_fails(self):
        for report in (None, "not json", "{}", totals(0, 0), totals("95", 100), totals(101, 100)):
            with self.subTest(report=report):
                out = self.run_script(report)
                self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
                self.assertIn("unreadable coverage report", out.stdout)

    def test_missing_or_old_coverage_fails_with_the_reason(self):
        for init in ("raise ImportError('no coverage')\n", "version_info = (7, 9, 2)\n"):
            with self.subTest(init=init):
                self.fake(init)
                out = self.run_script(totals(100, 100))
                self.assertEqual(out.returncode, 2, out.stdout + out.stderr)
                self.assertIn("coverage 7.10 or later is missing", out.stderr)
                self.assertFalse(self.calls.exists(), "it ran something without coverage")


if __name__ == "__main__":
    unittest.main()
