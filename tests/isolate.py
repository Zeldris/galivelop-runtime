"""Keeps the whole suite away from the real Ollama (retro of R12.5, P1; Q-81) and the real ``gmod`` (R13.8) of the
machine: a fake ``gmod``, which answers ``tests/examples/gmod/detect.json``, goes first in the ``PATH``.

Imported by ``tests/__init__.py``, so it runs when something first imports the ``tests`` package, at module load,
before any test of that run starts. That happens with the dotted and file forms (``python3 -m unittest
tests.test_x`` / ``tests/test_x.py``) and with ``unittest discover -s tests`` only because some loaded module
(``tests/test_isolation.py``, ``tests/test_worker.py``...) imports ``tests``. It is skipped by
``discover -s tests -p <pattern>`` when no matched module imports the ``tests`` package, and by running a test
file as a script (``python3 tests/test_x.py``) when that file does not import it. A test that needs another
Ollama patches ``GVRUN_OLLAMA_URL`` itself; a smoke test against the real one has to remove this on purpose,
in sight.
"""
import atexit
import os
import shlex
import shutil
import socket
import tempfile
from pathlib import Path

URL_ENV = "GVRUN_OLLAMA_URL"

# Bound but never listening: connections are refused, and no other bind to port 0 can get this port while the
# process lives.
_RESERVED = socket.socket()
_RESERVED.bind(("127.0.0.1", 0))
atexit.register(_RESERVED.close)

URL = "http://127.0.0.1:%d" % _RESERVED.getsockname()[1]
os.environ[URL_ENV] = URL

EXAMPLE = Path(__file__).resolve().parent / "examples" / "gmod" / "detect.json"
GMOD_DIR = tempfile.mkdtemp(prefix="gvrun-tests-gmod-")
atexit.register(shutil.rmtree, GMOD_DIR, ignore_errors=True)
GMOD = Path(GMOD_DIR) / "gmod"
GMOD.write_text("#!/bin/sh\nexec cat %s\n" % shlex.quote(str(EXAMPLE)), encoding="utf-8")
GMOD.chmod(0o700)
os.environ["PATH"] = GMOD_DIR + os.pathsep + os.environ.get("PATH", os.defpath)
