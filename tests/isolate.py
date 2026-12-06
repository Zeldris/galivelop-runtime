"""Keeps the whole suite away from the real Ollama of the machine (retro of R12.5, P1; Q-81).

Imported by ``tests/__init__.py``, so it runs as soon as anything imports the ``tests`` package: the file form
(``python3 -m unittest tests/test_x.py``) does, and under ``unittest discover -s tests`` (which loads the modules
as top-level ones) ``tests/test_isolation.py`` imports it on load. Either way, before any test runs. A test that needs another Ollama patches ``GRUN_OLLAMA_URL`` itself; a smoke test against the real
one has to remove this on purpose, in sight.
"""
import os
import socket

URL_ENV = "GRUN_OLLAMA_URL"


def closed_url() -> str:
    """A local URL where nothing listens: connection refused."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return "http://127.0.0.1:%d" % s.getsockname()[1]


URL = closed_url()
os.environ[URL_ENV] = URL
