"""R13.4: smoke test of the shape of ``GET /api/ps`` against the real Ollama of the machine (review of R12.5).

The rest of the suite never reaches the real Ollama (`tests/isolate.py`): this file points ``GVRUN_OLLAMA_URL`` at
`gvrun.ollama.DEFAULT_URL` on purpose, in sight, and only sends ``GET /api/ps`` (it loads and unloads nothing). Without
an Ollama there, the test is skipped with a reason that says so (``python3 -m unittest -v`` shows it)."""
import json
import os
import unittest
import urllib.error
from unittest import mock

from gvrun import ollama, status


class RealOllamaSmokeTest(unittest.TestCase):
    def ps(self):
        """The raw body of ``GET /api/ps`` from the real Ollama, or a visible skip when it does not answer."""
        try:
            return ollama._request(ollama.DEFAULT_URL, "/api/ps", timeout=status.TIMEOUT_S)
        except (OSError, urllib.error.URLError) as exc:
            self.skipTest("no Ollama answers at %s (%s): smoke test of /api/ps skipped" % (ollama.DEFAULT_URL, exc))

    def test_api_ps_has_the_shape_gvrun_reads(self):
        raw = self.ps()
        self.assertLessEqual(len(raw), ollama.MAX_BYTES)
        body = json.loads(raw.decode("utf-8"))
        self.assertIsInstance(body, dict)
        self.assertIsInstance(body.get("models"), list, "no list `models` in /api/ps: %r" % body)
        for item in body["models"]:
            self.assertIsInstance(item.get("name") or item.get("model"), str, item)
            self.assertIsInstance(item.get("size"), (int, float), item)
        with mock.patch.dict(os.environ, {ollama.URL_ENV: ollama.DEFAULT_URL}):  # the real one, on purpose
            state = status._ollama()
        self.assertTrue(state["reachable"])
        # a second read: a model may have come or gone in between, so only its form is compared
        self.assertTrue(all(isinstance(name, str) and name for name in state["loaded"]), state)


if __name__ == "__main__":
    unittest.main()
