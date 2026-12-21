"""R6.2: the published protocol `gvrun.run/1` (docs/protocol/gvrun.run.1.md): the summary line a worker writes when it
closes an entry validates against `schemas/gvrun.run.1.json`, whatever way the entry ended."""
import json
import unittest
from pathlib import Path

from gvrun.engine import Cancelled, EngineTimeout
from tests import jsonschema_lite as js
from tests.test_worker import FakeEngine, WorkerBase

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((ROOT / "schemas" / "gvrun.run.1.json").read_text(encoding="utf-8"))


def problems(value):
    return js.errors(value, SCHEMA, SCHEMA)


class RunLineSchemaTests(WorkerBase):
    def summaries(self):
        return [e for e in self.events() if e.get("schema") == "gvrun.run/1"]

    def run_entry(self, fn=None):
        self.add()
        self.make(FakeEngine(fn)).run()
        lines = self.summaries()
        self.assertEqual(len(lines), 1)
        return lines[0]

    def test_the_line_of_a_done_entry_is_valid(self):
        line = self.run_entry()
        self.assertEqual(problems(line), [])
        self.assertEqual((line["schema"], line["state"], line["errorCode"]), ("gvrun.run/1", "done", None))

    def test_the_line_of_a_failed_entry_is_valid_and_carries_the_code(self):
        def fn(*a):
            raise EngineTimeout("slow")

        line = self.run_entry(fn)
        self.assertEqual(problems(line), [])
        self.assertEqual((line["state"], line["errorCode"]), ("failed", "engine.timeout"))

    def test_the_line_of_a_cancelled_entry_is_valid(self):
        def fn(*a):
            self.q.cancel(1)
            raise Cancelled()

        line = self.run_entry(fn)
        self.assertEqual(problems(line), [])
        self.assertEqual((line["state"], line["errorCode"]), ("cancelled", None))

    def test_events_are_not_run_lines(self):
        self.add()
        self.make().run()
        events = [e for e in self.events() if "event" in e]
        self.assertTrue(events)
        for e in events:
            self.assertNotIn("schema", e)

    def test_the_checker_rejects_a_bad_line(self):
        good = {"schema": "gvrun.run/1", "app": "a", "entry": 1, "state": "done", "errorCode": None,
                "lockWaitMs": 0, "memoryWaitMs": 0, "runMs": 5}
        self.assertEqual(problems(good), [])
        self.assertNotEqual(problems(dict(good, schema="gvrun.run/0")), [])
        self.assertNotEqual(problems(dict(good, state="pending")), [])
        self.assertNotEqual(problems(dict(good, runMs=-1)), [])
        self.assertNotEqual(problems(dict(good, runMs=1.5)), [])
        del good["lockWaitMs"]
        self.assertIn("missing lockWaitMs", " ".join(problems(good)))


if __name__ == "__main__":
    unittest.main()
