import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# The old name, written in two halves so that this file does not contain it.
OLD = re.compile("g" + "run", re.IGNORECASE)
CHECKED = ("gvrun", "schemas", "tests")
# The only exception (R15.4, P-91a8zn): the old name of the format of resources.json, whole and only in these files.
OLD_FORMAT = "g" + "run.resources/0"
KEEP_OLD_FORMAT = ("gvrun/slots.py", "schemas/gvrun.resources.0.json", "tests/test_slots.py")


class OldNameTests(unittest.TestCase):
    def test_no_file_or_text_keeps_the_old_name(self):
        # R14.1: the rename is complete in the code, the schemas and the tests (docs keep it as history).
        found = []
        for folder in CHECKED:
            for path in sorted((ROOT / folder).rglob("*")):
                if not path.is_file() or "__pycache__" in path.parts:
                    continue
                rel = path.relative_to(ROOT).as_posix()
                if OLD.search(rel):
                    found.append(rel)
                    continue
                try:
                    text = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    continue
                if rel in KEEP_OLD_FORMAT:
                    text = text.replace(OLD_FORMAT, "")
                if OLD.search(text):
                    found.append(rel)
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
