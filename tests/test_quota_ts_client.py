"""R13.2: the TypeScript client of `docs/protocol/gvrun.quota.1.md` run with node against the real `gvrun quota`
(temporary state). Only the failures `gvrun` cannot produce on demand use a fake `gvrun`."""
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "protocol" / "gvrun.quota.1.md"
NODE = shutil.which("node")


def _node_skip_reason():
    if NODE is None:
        return "node is not installed"
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp) / "probe.mts"
        probe.write_text("const a: number = 1;\n", encoding="utf-8")
        done = subprocess.run([NODE, "--experimental-strip-types", str(probe)], capture_output=True, timeout=60)
    return None if done.returncode == 0 else "node cannot strip TypeScript types (needs 22.6 or later)"


SKIP = _node_skip_reason()

DRIVER = """import * as client from './client.mts';
const [name, ...args] = JSON.parse(process.argv[2]);
const result = await (client as any)[name](...args);
console.log(JSON.stringify(result ?? null));
"""


@unittest.skipIf(SKIP is not None and not os.environ.get("CI"), SKIP)
class TypeScriptClientTests(unittest.TestCase):
    def setUp(self):
        if SKIP is not None:
            self.fail(SKIP)  # only reached in CI, where skipping would hide the client
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        blocks = re.findall(r"^```ts\n(.*?)^```$", DOC.read_text(encoding="utf-8"), re.M | re.S)
        self.assertEqual(len(blocks), 1, "the protocol document has exactly one ts block")
        (self.tmp / "client.mts").write_text(blocks[0], encoding="utf-8")
        (self.tmp / "driver.mts").write_text(DRIVER, encoding="utf-8")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.state = self.tmp / "state"
        self.state.mkdir()
        limit = {"unit": "requests", "window": 3600, "max": 1, "reset": None, "checked": "2026-12-21",
                 "source": "test"}
        (self.state / "quotas.json").write_text(json.dumps(
            {"schema": "gvrun.quotas/0", "quotas": {"a": {"limits": [limit]}}}), encoding="utf-8")
        self.env = dict(os.environ, GALIVELOP_STATE_HOME=str(self.state), PATH=str(self.bin))
        self.shim('PYTHONPATH=%s exec %s -m gvrun "$@"' % (shlex.quote(str(ROOT)), shlex.quote(sys.executable)))

    def shim(self, body):
        path = self.bin / "gvrun"
        path.write_text("#!/bin/sh\n%s\n" % body, encoding="utf-8")
        path.chmod(0o755)

    def call(self, function, *args):
        child = subprocess.Popen(
            [NODE, "--experimental-strip-types", str(self.tmp / "driver.mts"), json.dumps([function, *args])],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env, text=True, start_new_session=True)

        def kill():
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            child.communicate()

        self.addCleanup(kill)
        out, err = child.communicate(timeout=60)
        self.assertEqual(child.returncode, 0, err)
        return json.loads(out), err

    def gvrun_status(self):
        done = subprocess.run([str(self.bin / "gvrun"), "quota", "status", "a", "--json"], env=self.env,
                              capture_output=True, text=True, timeout=60, check=True)
        return json.loads(done.stdout)["quotas"]["a"]

    def test_granted_then_exhausted_moves_to_the_next_provider(self):
        allowed, err = self.call("takeQuota", "a", 7)
        self.assertIs(allowed, True)
        self.assertNotIn("[gvrun]", err)
        self.assertEqual(self.gvrun_status()["spent"], {"requests": 1, "tokens": 7})
        allowed, err = self.call("takeQuota", "a")
        self.assertIs(allowed, False)
        self.assertIn("quota.exhausted", err)
        self.assertRegex(err, r"reintentar en \d+ s")

    def test_decimal_tokens_are_charged_rounded_up(self):
        allowed, err = self.call("takeQuota", "a", 175.5)
        self.assertIs(allowed, True)
        self.assertNotIn("[gvrun]", err)
        self.assertEqual(self.gvrun_status()["spent"], {"requests": 1, "tokens": 176})

    def test_unknown_name_warns_and_carries_on(self):
        allowed, err = self.call("takeQuota", "nobody")
        self.assertIs(allowed, True)
        self.assertIn("quota.unknown", err)

    def test_gvrun_missing_warns_and_carries_on(self):
        (self.bin / "gvrun").unlink()
        allowed, err = self.call("takeQuota", "a")
        self.assertIs(allowed, True)
        self.assertIn("ENOENT", err)
        blocked, err = self.call("blockQuota", "a", "30")
        self.assertIsNone(blocked)
        self.assertRegex(err, r"no se pudo bloquear a: .*ENOENT")

    def test_block_after_429_stops_the_next_take(self):
        before = time.time()
        _, err = self.call("blockQuota", "a", "120")
        self.assertNotIn("[gvrun]", err)
        self.assertTrue(before + 119 <= self.gvrun_status()["blocked_until"] <= time.time() + 121)
        allowed, err = self.call("takeQuota", "a")
        self.assertIs(allowed, False)
        self.assertIn("quota.exhausted", err)

    def test_exit_code_rules_without_valid_json(self):
        self.shim("echo 'not json'; exit 0")
        self.assertIs(self.call("takeQuota", "a")[0], True)
        self.shim("exit 75")
        self.assertIs(self.call("takeQuota", "a")[0], False)
        self.shim("echo '{'; exit 125")
        allowed, err = self.call("takeQuota", "a")
        self.assertIs(allowed, True)
        self.assertIn("se sigue: 125", err)

    def test_timeout_and_signal_warn_and_carry_on(self):
        self.shim("exec /bin/sleep 30")
        started = time.monotonic()
        allowed, err = self.call("takeQuota", "a", 0, 500)
        self.assertIs(allowed, True)
        self.assertIn("sin respuesta en 500 ms", err)
        self.assertLess(time.monotonic() - started, 20)
        self.shim("kill -TERM $$")
        allowed, err = self.call("takeQuota", "a")
        self.assertIs(allowed, True)
        self.assertIn("muerto por SIGTERM", err)

    def test_retry_after_values(self):
        now = 1_800_000_000_000  # 2027-01-15T08:00:00Z
        cases = [(None, 60), ("", 60), ("soon", 60), ("-5", 60), ("1.5", 60), ("0", 1), ("30", 30),
                 (" 30 ", 30), ("86401", 86400), ("9" * 400, 86400),
                 ("Fri, 15 Jan 2027 08:01:30 GMT", 90), ("Fri, 15 Jan 2027 07:00:00 GMT", 1),
                 ("Sat, 15 Jan 2028 08:00:00 GMT", 86400), ("Fri, nonsense GMT", 60)]
        for header, seconds in cases:
            with self.subTest(header=header):
                self.assertEqual(self.call("retryAfterSeconds", header, now)[0], seconds)


if __name__ == "__main__":
    unittest.main()
