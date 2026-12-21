"""Every error code the code raises has a message in both languages."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAISED = re.compile(r'GvrunError\(\s*"([a-z_]+\.[a-z_]+)"')


class ErrorCodeTests(unittest.TestCase):
    def raised(self):
        codes = set()
        for path in (ROOT / "gvrun").glob("*.py"):
            codes |= set(RAISED.findall(path.read_text(encoding="utf-8")))
        return codes

    def test_the_scan_finds_the_codes(self):
        self.assertIn("worker.lock_failed", self.raised())  # a scan that finds nothing proves nothing

    def test_every_raised_code_has_a_message_in_each_language(self):
        for lang in ("en", "es"):
            keys = json.loads((ROOT / "gvrun" / "locales" / (lang + ".json")).read_text(encoding="utf-8"))
            missing = sorted(c for c in self.raised() if "error." + c not in keys)
            self.assertEqual(missing, [], "no message in %s.json for: %s" % (lang, ", ".join(missing)))


if __name__ == "__main__":
    unittest.main()
