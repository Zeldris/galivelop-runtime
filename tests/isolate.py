"""Keeps the whole suite away from the real Ollama of the machine (retro of R12.5, P1; Q-81).

Imported by ``tests/__init__.py``, so it runs when something first imports the ``tests`` package, at module load,
before any test of that run starts. That happens with the dotted and file forms (``python3 -m unittest
tests.test_x`` / ``tests/test_x.py``) and with ``unittest discover -s tests`` only because some loaded module
(``tests/test_isolation.py``, ``tests/test_worker.py``...) imports ``tests``. It is skipped by
``discover -s tests -p <pattern>`` when no matched module imports the ``tests`` package, and by running a test
file as a script (``python3 tests/test_x.py``) when that file does not import it. A test that needs another
Ollama patches ``GRUN_OLLAMA_URL`` itself; a smoke test against the real one has to remove this on purpose,
in sight.
"""
import atexit
import os
import socket

URL_ENV = "GRUN_OLLAMA_URL"

# Bound but never listening: connections are refused, and no other bind to port 0 can get this port while the
# process lives.
_RESERVED = socket.socket()
_RESERVED.bind(("127.0.0.1", 0))
atexit.register(_RESERVED.close)

URL = "http://127.0.0.1:%d" % _RESERVED.getsockname()[1]
os.environ[URL_ENV] = URL
