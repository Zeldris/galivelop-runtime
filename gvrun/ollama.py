"""Ollama eviction (D-7) and the local-host check (invariant 11).

Adapted from gimg@HEAD gimg/engine_sdcpp.py (``ollama_loaded``, ``ollama_unload`` and the wait), without gimg."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.parse
import urllib.error  # noqa: F401  (HTTPError on a refused redirect)
import urllib.request

from . import machine_lock
from .errors import GvrunError

URL_ENV = "GVRUN_OLLAMA_URL"
DEFAULT_URL = "http://localhost:11434"
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")
MODES = ("unload", "abort", "ignore")
MAX_BYTES = 1024 * 1024


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect (invariant 11): the 3xx is raised as an `HTTPError`, a failure like any other."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


# never through a proxy, never to another host by redirect
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def shown_url(url: str) -> str:
    """`url` without its credentials, to be shown: everything from after the scheme (without one, from the start) to
    the last ``@`` becomes ``***``. The last ``@`` of the whole text, not only of the authority: a password with an
    unescaped ``/``, ``?`` or ``#`` ends the authority early. Plain text work: never an exception, also on a URL that
    does not parse."""
    if "@" not in url:
        return url
    scheme = re.match(r"[A-Za-z][A-Za-z0-9+.-]*://", url)
    return (scheme.group() if scheme else "") + "***@" + url.rpartition("@")[2]


def check_local(url) -> str:
    """The URL without a trailing ``/``, if it is http(s) on a local host and has no ``user[:password]@``; else
    `GvrunError`, never with the credentials (`shown_url`). Refused before any name is looked up: `http.client` would
    hand ``user:password@host`` to the resolver (invariant 11)."""
    try:
        parts = urllib.parse.urlsplit(url if isinstance(url, str) else "")
        host = parts.hostname or ""
    except ValueError:
        parts, host = None, ""
    if parts is None or parts.scheme not in ("http", "https"):
        raise GvrunError("engine.ollama_url", url=shown_url(str(url)))
    if ("@" in url or parts.query or parts.fragment or parts.path not in ("", "/") or "?" in url or "#" in url):
        raise GvrunError("engine.ollama_url", url=shown_url(url))
    if host.lower() not in LOCAL_HOSTS:
        raise GvrunError("net.non_local_host", host=host)
    return url.rstrip("/")


def _request(url, path, body=None, timeout=10.0):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url + path, data=data, method="GET" if data is None else "POST",
                                 headers={"Content-Type": "application/json"})
    with _OPENER.open(req, timeout=timeout) as resp:
        return resp.read(MAX_BYTES + 1)


def names(raw) -> list:
    """Names of the models in memory (``size > 0``) in the body `raw` of an ``/api/ps`` answer; a body that is too
    big, not JSON or of an odd shape is ``[]``, never an exception."""
    try:
        if len(raw) > MAX_BYTES:
            return []
        models = json.loads(raw.decode("utf-8")).get("models")
        out = []
        for item in models if isinstance(models, list) else ():
            size = item.get("size")
            name = item.get("name") or item.get("model")
            if isinstance(name, str) and isinstance(size, (int, float)) and not isinstance(size, bool) and size > 0:
                out.append(name)
        return out
    except Exception:  # bad JSON, too deep, or an odd shape: nothing is loaded
        return []


def loaded(url, timeout: float = 2.0) -> list:
    """Names of the models Ollama has in memory (``size > 0``); any network or JSON error is ``[]``."""
    try:
        raw = _request(url, "/api/ps", timeout=timeout)
    except Exception:  # network (OSError, HTTPException): nothing is loaded
        return []
    return names(raw)


def unload(url, name, timeout: float = 10.0) -> None:
    """Ask Ollama to drop model `name` (generate and embed endpoints); errors are ignored."""
    for path, body in (("/api/generate", {"model": name, "keep_alive": 0}),
                       ("/api/embed", {"model": name, "input": "", "keep_alive": 0})):
        try:
            _request(url, path, body, timeout)
        except Exception:
            pass


def evict(machine, should_cancel=None, *, wait_s: float = 15.0, poll_s: float = 1.0) -> list:
    """Free the memory Ollama holds, by ``machine["engine"]["ollama"]``: ``unload`` (default), ``abort`` or
    ``ignore``. Returns the models unloaded. Models that stay loaded: ``engine.ollama_loaded``. The wait polls
    `should_cancel` (true raises `machine_lock.WaitCancelled`)."""
    engine = machine.get("engine") or {}
    mode = engine.get("ollama", "unload")
    url = check_local(os.environ.get(URL_ENV) or engine.get("ollamaUrl") or DEFAULT_URL)
    if mode == "ignore":
        return []
    models = loaded(url)
    if not models:
        return []
    if mode == "abort":
        raise GvrunError("engine.ollama_loaded", models=", ".join(models))
    for name in models:
        if should_cancel is not None and should_cancel():
            raise machine_lock.WaitCancelled()
        unload(url, name)
    deadline = time.monotonic() + wait_s
    while True:
        if should_cancel is not None and should_cancel():
            raise machine_lock.WaitCancelled()
        left = loaded(url)
        if not left:
            return models
        if time.monotonic() >= deadline:
            raise GvrunError("engine.ollama_loaded", models=", ".join(left))
        time.sleep(poll_s)
