import contextlib
import errno
import fcntl
import http.client
import io
import json
import os
import socket
import stat
import struct
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

from gvrun import fsutil, paths, queue, server
from gvrun.errors import GvrunError


class ServerBase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        env = mock.patch.dict(os.environ, {"GALIVELOP_STATE_HOME": str(root / "state"), "GALIVELOP_LANG": "en"})
        env.start()
        self.addCleanup(env.stop)
        self.data = root / "data"
        self.q = queue.Queue(self.data)
        self.app = server.App(self.q, self.data, version="9.9")
        self.httpd = server.make_server(0, self.app)
        self.thread = server.start_thread(self.httpd)
        self.addCleanup(self.stop)
        self.port = self.httpd.server_address[1]

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def call(self, method, path, body=None, headers=None, raw=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            hdrs = dict(headers or {})
            data = raw
            if body is not None:
                data = json.dumps(body).encode()
            if data is not None:
                hdrs.setdefault("Content-Type", "application/json")
            conn.request(method, path, body=data, headers=hdrs)
            resp = conn.getresponse()
            payload = resp.read()
            return resp.status, resp, payload
        finally:
            conn.close()

    def json(self, method, path, body=None, **kw):
        status, resp, payload = self.call(method, path, body, **kw)
        return status, json.loads(payload.decode()), resp

    def error(self, method, path, body=None, **kw):
        status, data, _ = self.json(method, path, body, **kw)
        return status, data["error"]["code"], data

    def add(self, n=1, **kw):
        return self.q.enqueue([{"project": "p", "n": i} for i in range(n)], **kw)

    def hold_worker(self):
        path = paths.worker_lock_path(self.data)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        self.addCleanup(os.close, fd)


class SecurityTests(ServerBase):
    def test_a_foreign_host_is_403_bad_host_on_every_method(self):
        for method in ("GET", "POST", "PUT", "DELETE", "OPTIONS", "HEAD"):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            conn.putrequest(method, "/api/health", skip_host=True)
            conn.putheader("Host", "evil.example:%d" % self.port)
            conn.endheaders()
            resp = conn.getresponse()
            body = resp.read()
            conn.close()
            self.assertEqual(resp.status, 403, method)
            if method != "HEAD":
                self.assertEqual(json.loads(body)["error"]["code"], "api.bad_host", method)

    def test_the_host_needs_this_port(self):
        self.assertEqual(self.error("GET", "/api/health", headers={"Host": "127.0.0.1:1"})[:2], (403, "api.bad_host"))
        self.assertEqual(self.error("GET", "/api/health", headers={"Host": "127.0.0.1"})[:2], (403, "api.bad_host"))

    def test_localhost_with_the_port_is_accepted(self):
        status, data, _ = self.json("GET", "/api/health", headers={"Host": "localhost:%d" % self.port})
        self.assertEqual((status, data["ok"]), (200, True))

    def test_a_foreign_origin_is_403_bad_origin(self):
        for origin in ("http://evil.example", "http://127.0.0.1:1", "null"):
            self.assertEqual(self.error("GET", "/api/health", headers={"Origin": origin})[:2],
                             (403, "api.bad_origin"), origin)

    def test_the_own_origin_is_accepted(self):
        status, _, _ = self.json("GET", "/api/health", headers={"Origin": "http://127.0.0.1:%d" % self.port})
        self.assertEqual(status, 200)

    def test_sec_fetch_site(self):
        for site in ("cross-site", "same-site"):
            self.assertEqual(self.error("GET", "/api/health", headers={"Sec-Fetch-Site": site})[:2],
                             (403, "api.bad_origin"), site)
        for site in ("same-origin", "none"):
            self.assertEqual(self.json("GET", "/api/health", headers={"Sec-Fetch-Site": site})[0], 200, site)

    def test_the_check_comes_before_the_route_and_the_body(self):
        status, code, _ = self.error("POST", "/api/nothing/here", raw=b"not json", headers={"Host": "x:1"})
        self.assertEqual((status, code), (403, "api.bad_host"))

    def test_the_message_is_rendered_in_the_asked_language(self):
        _, _, data = self.error("GET", "/api/health", headers={"Host": "x:1", "Accept-Language": "es"})
        self.assertEqual(data["error"]["message"], "la cabecera Host no es la de este servidor local")
        _, _, data = self.error("GET", "/api/health?lang=en", headers={"Host": "x:1"})
        self.assertIn("Host header", data["error"]["message"])


class RequestErrorTests(ServerBase):
    def test_unknown_path_and_wrong_method(self):
        self.assertEqual(self.error("GET", "/api/nothing")[:2], (404, "api.not_found"))
        self.assertEqual(self.error("GET", "/")[:2], (404, "api.not_found"))
        self.assertEqual(self.error("GET", "/api/queue/pause")[:2], (405, "api.method_not_allowed"))
        self.assertEqual(self.error("DELETE", "/api/health")[:2], (405, "api.method_not_allowed"))

    def test_bodies(self):
        self.assertEqual(self.error("POST", "/api/queue/pause", raw=b"{}", headers={"Content-Type": "text/plain"})[:2],
                         (415, "api.content_type"))
        self.assertEqual(self.error("POST", "/api/queue/pause", raw=b"[]")[:2], (400, "api.bad_json"))
        self.assertEqual(self.error("POST", "/api/queue/pause", raw=b"{")[:2], (400, "api.bad_json"))
        self.assertEqual(self.error("POST", "/api/queue/pause", body={"x": 1})[:2], (400, "api.bad_param"))
        with mock.patch.object(server, "MAX_BODY", 4):
            self.assertEqual(self.error("POST", "/api/queue/pause", raw=b"{ }  ")[:2], (413, "api.body_too_large"))

    def test_an_unexpected_exception_is_500_api_unexpected(self):
        def boom(req):
            raise RuntimeError("boom")
        self.httpd.add_route("GET", "/api/boom", boom)
        with self.assertLogs("gvrun.server", "ERROR") as logs:
            status, code, data = self.error("GET", "/api/boom")
        self.assertEqual((status, code), (500, "api.unexpected"))
        self.assertEqual(data["error"]["params"]["message"], "RuntimeError")
        self.assertNotIn("boom", json.dumps(data))  # the text of the exception stays out of the response...
        self.assertIn("boom", "\n".join(logs.output))  # ...and goes to the log

    def test_the_route_comes_before_the_body(self):
        bad = {"raw": b"x", "headers": {"Content-Type": "text/plain"}}
        self.assertEqual(self.error("POST", "/api/nothing", **bad)[:2], (404, "api.not_found"))
        self.assertEqual(self.error("GET", "/api/queue/pause", **bad)[:2], (405, "api.method_not_allowed"))
        self.assertEqual(self.error("POST", "/api/health", **bad)[:2], (405, "api.method_not_allowed"))
        self.assertEqual(self.error("POST", "/api/queue/pause", **bad)[:2], (415, "api.content_type"))

    def test_an_unread_big_body_still_gets_a_clean_404_and_405(self):
        big = b" " * 1_000_000
        # small socket buffers, so the client is still sending when the server answers (else the reset hides)
        self.httpd.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        real = socket.create_connection

        def small(*a, **kw):
            sock = real(*a, **kw)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 4096)
            return sock
        patch = mock.patch.object(http.client.socket, "create_connection", small)
        patch.start()
        self.addCleanup(patch.stop)
        self.assertEqual(self.error("POST", "/api/nothing", raw=big)[:2], (404, "api.not_found"))
        self.assertEqual(self.error("POST", "/api/health", raw=big)[:2], (405, "api.method_not_allowed"))

    def test_405_carries_allow(self):
        _, _, resp = self.json("GET", "/api/queue/pause")
        self.assertEqual(resp.getheader("Allow"), "POST")
        _, _, resp = self.json("DELETE", "/api/health")
        self.assertEqual(resp.getheader("Allow"), "GET")
        _, _, resp = self.json("POST", "/api/health", raw=b"{}")
        self.assertEqual(resp.getheader("Allow"), "GET")
        _, _, resp = self.json("GET", "/api/nothing")
        self.assertIsNone(resp.getheader("Allow"))

    def test_unknown_method_405_allow_lists_the_methods_of_that_path(self):
        self.httpd.add_route("PUT", "/api/health", lambda req: {})
        status, data, resp = self.json("FOO", "/api/health")
        self.assertEqual((status, data["error"]["code"]), (405, "api.method_not_allowed"))
        self.assertEqual(resp.getheader("Allow"), "GET, PUT")
        _, _, resp = self.json("FOO", "/api/queue/pause")
        self.assertEqual(resp.getheader("Allow"), "POST")
        _, _, resp = self.json("FOO", "/api/nothing")
        self.assertEqual(resp.getheader("Allow"), "GET, POST, PUT")  # no route: the generic list

    def test_add_route_rejects_a_method_that_could_never_be_reached(self):
        with self.assertRaises(ValueError) as ctx:
            self.httpd.add_route("DELETE", "/api/x", lambda req: {})
        self.assertIn("DELETE", str(ctx.exception))
        self.assertEqual(self.error("DELETE", "/api/x")[:2], (404, "api.not_found"))

    def test_content_length_is_ascii_digits_and_zeros_are_valid(self):
        def post(length):
            return self.call("POST", "/api/queue/pause", raw=b"{}   ", headers={"Content-Length": length})[0]
        self.assertEqual(post("0000000005"), 200)  # RFC 9110: 1*DIGIT; zeros do not count against the limit
        self.assertEqual(post("0005"), 200)
        for bad in ("+5", "5.0", "0x5", "-5"):
            with self.subTest(bad):
                status, resp, payload = self.call("POST", "/api/queue/pause", raw=b"{}   ",
                                                  headers={"Content-Length": bad})
                self.assertEqual((status, json.loads(payload)["error"]["code"]), (411, "api.length_required"))

    def test_the_error_body_has_code_params_and_message(self):
        _, _, data = self.error("POST", "/api/queue/9/cancel", body={})
        self.assertEqual(data["error"]["code"], "queue.unknown")
        self.assertEqual(data["error"]["params"], {"id": "9"})
        self.assertIn("9", data["error"]["message"])


class MalformedRequestTests(ServerBase):
    """Requests `http.client` cannot produce: raw sockets."""

    def connect(self):
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=20)
        self.addCleanup(sock.close)
        return sock

    def exchange(self, data, half_close=False):
        """Send `data`, read until the server closes: ``(status, body)``; status None = a headerless (0.9) reply."""
        sock = self.connect()
        sock.sendall(data)
        if half_close:
            sock.shutdown(socket.SHUT_WR)
        reply = b""
        while True:
            chunk = sock.recv(65536)
            if not chunk:
                break
            reply += chunk
        status = None
        if reply.startswith(b"HTTP/"):
            head, _, reply = reply.partition(b"\r\n\r\n")
            status = int(head.split()[1])
        return status, json.loads(reply)

    def request(self, line, *headers, body=b"", half_close=False):
        head = [line, "Host: 127.0.0.1:%d" % self.port] + list(headers)
        return self.exchange(("\r\n".join(head) + "\r\n\r\n").encode("latin-1") + body, half_close)

    def short_timeout(self):
        patch = mock.patch.object(server.Handler, "timeout", 1.0)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_request_line_the_library_rejects_is_a_json_bad_request(self):
        """Invariant that already held. Before a valid version is read the reply has no status line (HTTP/0.9)."""
        for name, line, status in (("one word", b"GARBAGE\r\n", None), ("bad version", b"GET / HTTP/x\r\n", None),
                                   ("version 2", b"GET / HTTP/2.0\r\n", None),
                                   ("four words", b"GET / x HTTP/1.1\r\n", 400)):
            with self.subTest(name):
                got, data = self.exchange(line)
                self.assertEqual((got, data["error"]["code"]), (status, "api.bad_request"))
                self.assertEqual(data["error"]["message"], "malformed request")

    def test_a_too_long_line_or_too_many_headers_keep_their_4xx_status(self):
        """Invariant that already held: 414 and 431 stay, with the api.bad_request body."""
        status, data = self.exchange(b"G" * 65537)
        self.assertEqual((status, data["error"]["code"]), (414, "api.bad_request"))
        headers = b"".join(b"X-%d: 1\r\n" % i for i in range(101))
        status, data = self.exchange(b"GET / HTTP/1.1\r\n" + headers)
        self.assertEqual((status, data["error"]["code"]), (431, "api.bad_request"))

    def test_an_unacceptable_path_is_404_even_where_a_route_would_match(self):
        """Invariant that already held: not UTF-8, empty, "..", NUL and backslash segments reach no handler."""
        seen = []
        self.httpd.add_route("GET", "/api/x/{p}", lambda req: seen.append(req.params["p"]) or {})
        for path in ("/api/x/%FF", "/api/x/", "/api/x/%2E%2E", "/api/x/%00", "/api/x/a%5Cb"):
            with self.subTest(path):
                status, data = self.request("GET %s HTTP/1.1" % path)
                self.assertEqual((status, data["error"]["code"]), (404, "api.not_found"))
                self.assertEqual(data["error"]["params"], {"path": path})
        self.assertEqual(seen, [])

    def test_a_target_that_is_not_a_path_is_404(self):
        """Invariant that already held."""
        status, data = self.request("OPTIONS * HTTP/1.1")
        self.assertEqual((status, data["error"]["code"], data["error"]["params"]),
                         (404, "api.not_found", {"path": "*"}))

    def test_a_body_that_never_arrives_is_400_bad_json_after_the_timeout(self):
        """Invariant that already held: the connection stays open, only the read timeout can end the wait."""
        self.short_timeout()
        status, data = self.request("POST /api/queue/pause HTTP/1.1", "Content-Type: application/json",
                                    "Content-Length: 10")
        self.assertEqual((status, data["error"]["code"]), (400, "api.bad_json"))
        self.assertFalse(self.q.is_paused())

    def test_a_body_cut_short_is_400_bad_json(self):
        """Invariant that already held: a valid JSON prefix shorter than Content-Length is not accepted."""
        status, data = self.request("POST /api/queue/pause HTTP/1.1", "Content-Type: application/json",
                                    "Content-Length: 10", body=b"{}", half_close=True)
        self.assertEqual((status, data["error"]["code"]), (400, "api.bad_json"))
        self.assertFalse(self.q.is_paused())

    def test_a_404_does_not_wait_for_a_body_over_the_limit(self):
        """Invariant that already held: nothing of the body is sent; reading it would outlast the client timeout."""
        status, data = self.request("POST /api/nothing HTTP/1.1", "Content-Length: %d" % (server.MAX_BODY + 1))
        self.assertEqual((status, data["error"]["code"]), (404, "api.not_found"))

    def test_a_404_survives_a_body_cut_short_or_never_sent(self):
        """Invariant that already held: discarding the body ends on EOF or on the timeout and still answers."""
        status, data = self.request("POST /api/nothing HTTP/1.1", "Content-Length: 10", body=b"{}", half_close=True)
        self.assertEqual((status, data["error"]["code"]), (404, "api.not_found"))
        self.short_timeout()
        status, data = self.request("POST /api/nothing HTTP/1.1", "Content-Length: 10")
        self.assertEqual((status, data["error"]["code"]), (404, "api.not_found"))

    def test_a_client_that_resets_the_connection_is_not_a_server_error(self):
        """Invariant that already held: the reset is swallowed, `handle_error` (a traceback) is never reached."""
        raised, done = [], threading.Event()
        real_one = server.BaseHTTPRequestHandler.handle_one_request
        real_shutdown = self.httpd.shutdown_request

        def spy(handler):
            try:
                real_one(handler)
            except Exception as exc:
                raised.append(exc)
                raise

        def finished(request):
            real_shutdown(request)
            done.set()
        with mock.patch.object(server.BaseHTTPRequestHandler, "handle_one_request", spy), \
                mock.patch.object(self.httpd, "shutdown_request", finished), \
                mock.patch.object(self.httpd, "handle_error") as handle_error:
            sock = self.connect()
            sock.sendall(b"GET /api")
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))  # close with a RST
            sock.close()
            self.assertTrue(done.wait(20))
        self.assertEqual([type(e) for e in raised], [ConnectionResetError])
        handle_error.assert_not_called()

    def test_q_values_order_accept_language_and_a_bad_one_discards_its_language(self):
        """Invariant that already held. The default language here is en."""
        for accept, message in (("en;q=0.5, es;q=0.9", "la cabecera Host no es la de este servidor local"),
                                ("es;q=abc, en;q=0.1", "the Host header is not this local server")):
            with self.subTest(accept):
                _, _, data = self.error("GET", "/api/health", headers={"Host": "x:1", "Accept-Language": accept})
                self.assertEqual(data["error"]["message"], message)

    def test_an_error_that_cannot_be_rendered_still_answers_with_its_code(self):
        """Invariant that already held: a param named like an argument of `make_error` breaks the rendering."""
        def clash(req):
            raise GvrunError("api.bad_param", errors=1, name="x")
        self.httpd.add_route("GET", "/api/clash", clash)
        status, _, data = self.error("GET", "/api/clash")
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], {"code": "api.bad_param", "params": {}, "message": "api.bad_param"})

    def test_requests_are_logged_only_with_gvrun_debug(self):
        """Invariant that already held."""
        for value, logged in (("0", False), ("1", True)):
            with self.subTest(value), mock.patch.dict(os.environ, {"GVRUN_DEBUG": value}), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(self.call("GET", "/api/health")[0], 200)
            self.assertEqual('"GET /api/health HTTP/1.1" 200' in err.getvalue(), logged, value)


class AddRouteTests(ServerBase):
    def test_application_routes_and_their_errors_with_the_application_table(self):
        self.app.errors = {"exact": {422: ("img.blocked",)}}
        seen = {}

        def mine(req):
            seen["params"], seen["lang"], seen["app"] = req.params, req.lang, req.app
            return {"p": req.params["p"]}

        def blocked(req):
            raise GvrunError("img.blocked", why="x")
        self.httpd.add_route("GET", "/api/projects/{p}", mine)
        self.httpd.add_route("POST", "/api/blocked", blocked)
        self.assertEqual(self.json("GET", "/api/projects/zed")[:2], (200, {"p": "zed"}))
        self.assertIs(seen["app"], self.app)
        self.assertEqual(self.error("POST", "/api/blocked", body={})[:2], (422, "img.blocked"))

    def test_a_segment_matches_only_one_segment(self):
        self.httpd.add_route("GET", "/api/x/{p}", lambda req: {})
        self.assertEqual(self.error("GET", "/api/x/a%2Fb")[:2], (404, "api.not_found"))
        self.assertEqual(self.error("GET", "/api/x/a/b")[:2], (404, "api.not_found"))
        self.assertEqual(self.json("GET", "/api/x/a")[0], 200)


class StatusTableTests(unittest.TestCase):
    def test_exact(self):
        for code, status in (("api.bad_host", 403), ("api.bad_origin", 403), ("queue.unknown", 404),
                             ("queue.batch_not_found", 404), ("api.not_found", 404), ("api.method_not_allowed", 405),
                             ("api.length_required", 411), ("api.body_too_large", 413), ("api.content_type", 415),
                             ("serve.already_running", 409), ("serve.port_busy", 409), ("queue.not_cancellable", 409),
                             ("queue.not_movable", 409), ("queue.not_running", 409), ("queue.bad_state", 409),
                             ("queue.bad_move", 400), ("api.bad_param", 400), ("api.bad_json", 400)):
            self.assertEqual(server.status_for(code), status, code)

    def test_server_faults_come_before_the_bad_pattern(self):
        self.assertEqual(server.status_for("queue.bad_progress"), 500)
        self.assertEqual(server.status_for("x.bad_thing"), 400)

    def test_exact_comes_before_bad(self):
        self.assertEqual(server.status_for("api.bad_host"), 403)
        self.assertEqual(server.status_for("queue.bad_state"), 409)

    def test_prefix_comes_before_bad_and_suffix(self):
        self.assertEqual(server.status_for("path.outside"), 400)
        self.assertEqual(server.status_for("net.non_local_host"), 400)
        self.assertEqual(server.status_for("x.y", {"prefix": (("x.", 422),)}), 422)
        self.assertEqual(server.status_for("x.bad_y", {"prefix": (("x.", 422),)}), 422)

    def test_bad_comes_before_suffix(self):
        self.assertEqual(server.status_for("a.bad_unknown"), 400)
        self.assertEqual(server.status_for("a.bad_x", {"suffix": ((".bad_x", 418),)}), 400)

    def test_suffix_then_default_500(self):
        self.assertEqual(server.status_for("a.invalid"), 400)
        self.assertEqual(server.status_for("a.b_invalid"), 400)
        self.assertEqual(server.status_for("a.unknown"), 400)
        self.assertEqual(server.status_for("a.thing", {"suffix": ((".thing", 418),)}), 418)
        self.assertEqual(server.status_for("whatever.else"), 500)
        self.assertEqual(server.status_for("queue.corrupt"), 500)

    def test_the_application_table_comes_first_at_each_step(self):
        extra = {"faults": ("img.bad_pixel",), "exact": {422: ("img.blocked", "queue.unknown")}}
        self.assertEqual(server.status_for("img.bad_pixel", extra), 500)
        self.assertEqual(server.status_for("img.bad_pixel"), 400)
        self.assertEqual(server.status_for("img.blocked", extra), 422)
        self.assertEqual(server.status_for("queue.unknown", extra), 422)
        self.assertEqual(server.status_for("queue.unknown"), 404)

    def test_a_fault_of_the_application_beats_its_own_exact(self):
        extra = {"faults": ("a.b",), "exact": {422: ("a.b",)}}
        self.assertEqual(server.status_for("a.b", extra), 500)


class MakeServerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name).resolve() / "data"
        self.app = server.App(queue.Queue(self.data), self.data)

    def code(self, fn, *args, **kw):
        with self.assertRaises(GvrunError) as ctx:
            fn(*args, **kw)
        return ctx.exception.code, ctx.exception.params

    def test_binds_only_to_loopback_and_port_zero_is_free(self):
        httpd = server.make_server(0, self.app)
        self.addCleanup(httpd.server_close)
        host, port = httpd.server_address
        self.assertEqual(host, "127.0.0.1")
        self.assertGreater(port, 0)

    def test_non_local_host_is_net_non_local_host(self):
        for host in ("0.0.0.0", "example.com", "192.168.1.5", "::"):
            self.assertEqual(self.code(server.make_server, 0, self.app, host=host),
                             ("net.non_local_host", {"host": host}), host)

    def test_ipv6_loopback_is_refused_with_the_same_code(self):
        self.assertEqual(self.code(server.make_server, 0, self.app, host="::1")[0], "net.non_local_host")

    def test_localhost_binds_to_the_loopback_address(self):
        httpd = server.make_server(0, self.app, host="localhost")
        self.addCleanup(httpd.server_close)
        self.assertEqual(httpd.server_address[0], "127.0.0.1")

    def test_a_busy_port_is_serve_port_busy(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            sock.listen()
            port = sock.getsockname()[1]
            self.assertEqual(self.code(server.make_server, port, self.app), ("serve.port_busy", {"port": port}))

    def test_bad_port_is_api_bad_param(self):
        for port in (70000, -1, "x", 1.5, True, None):
            self.assertEqual(self.code(server.make_server, port, self.app), ("api.bad_param", {"name": "port"}), port)

    def test_other_os_errors_are_not_port_busy(self):
        err = PermissionError(errno.EACCES, "Permission denied", "/secret/path")
        with mock.patch.object(server, "Server", side_effect=err):
            code, params = self.code(server.make_server, 80, self.app)
        self.assertEqual(code, "api.unexpected")
        self.assertEqual(params["message"], "PermissionError")  # the OSError text can carry paths

    def test_texts_exist_in_every_language(self):
        for lang in ("en", "es"):
            for code in ("serve.port_busy", "serve.already_running", "serve.lock_failed", "api.preview_too_large",
                         "api.bad_host", "api.bad_origin"):
                text = GvrunError(code, port=1, url="u", path="p", limit=1).message(lang)
                self.assertNotEqual(text, "error." + code, (lang, code))


class HealthTests(ServerBase):
    def test_health(self):
        status, data, _ = self.json("GET", "/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"ok": True, "api": 1, "version": "9.9", "pid": os.getpid(), "port": self.port,
                                "paused": False, "worker": False})

    def test_health_sees_the_pause_and_the_worker(self):
        self.q.pause()
        self.hold_worker()
        data = self.json("GET", "/api/health")[1]
        self.assertEqual((data["paused"], data["worker"]), (True, True))


class QueueRouteTests(ServerBase):
    def test_non_finite_estimate_keeps_the_json_valid(self):
        self.add(1)
        self.q._estimate = lambda e: float("inf")
        status, _, payload = self.call("GET", "/api/queue")
        self.assertEqual(status, 200)

        def reject(token):
            raise AssertionError("invalid JSON constant %s" % token)
        data = json.loads(payload.decode(), parse_constant=reject)
        self.assertNotIn("estimateMs", data[0])

    def test_list_with_state_filter_and_pause_header(self):
        self.add(2)
        self.hold_worker()
        self.q.claim()
        status, data, resp = self.json("GET", "/api/queue")
        self.assertEqual((status, [e["state"] for e in data], resp.getheader("X-Queue-Paused")),
                         (200, ["running", "queued"], "0"))
        self.assertEqual([e["id"] for e in self.json("GET", "/api/queue?state=queued")[1]], [2])
        self.q.pause()
        self.assertEqual(self.json("GET", "/api/queue")[2].getheader("X-Queue-Paused"), "1")

    def test_list_rejects_an_unknown_state_and_hides_the_preview_path(self):
        self.assertEqual(self.error("GET", "/api/queue?state=bogus")[:2], (400, "api.bad_param"))
        self.add()
        self.hold_worker()
        self.q.claim()
        self.q.set_preview(1, str(self.data / "p.png"))
        self.assertNotIn("preview", self.json("GET", "/api/queue")[1][0])

    def test_preview(self):
        self.add(2)
        self.hold_worker()
        self.q.claim()
        (self.data / "p.png").write_bytes(b"\x89PNG-bytes")
        self.q.set_preview(1, str(self.data / "p.png"))
        status, resp, payload = self.call("GET", "/api/queue/1/preview")
        self.assertEqual((status, resp.getheader("Content-Type"), payload), (200, "image/png", b"\x89PNG-bytes"))
        self.assertEqual(self.error("GET", "/api/queue/2/preview")[:2], (404, "api.not_found"))
        self.assertEqual(self.error("GET", "/api/queue/9/preview")[:2], (404, "queue.unknown"))
        self.assertEqual(self.error("GET", "/api/queue/x/preview")[:2], (400, "api.bad_param"))

    def test_preview_relative_path_is_the_data_folders_not_the_cwd(self):
        self.add(1)
        self.hold_worker()
        self.q.claim()
        (self.data / "rel.png").write_bytes(b"data-one")
        elsewhere = self.data.parent / "cwd"
        elsewhere.mkdir()
        (elsewhere / "rel.png").write_bytes(b"cwd-one")
        self.q.set_preview(1, "rel.png")
        old = os.getcwd()
        os.chdir(elsewhere)
        self.addCleanup(os.chdir, old)
        self.assertEqual(self.call("GET", "/api/queue/1/preview")[::2], (200, b"data-one"))

    def test_preview_type_follows_the_extension_and_unknown_is_not_found(self):
        self.add(1)
        self.hold_worker()
        self.q.claim()
        (self.data / "a.jpg").write_bytes(b"jpg")
        (self.data / "a.txt").write_bytes(b"text")
        self.q.set_preview(1, str(self.data / "a.jpg"))
        status, resp, _ = self.call("GET", "/api/queue/1/preview")
        self.assertEqual((status, resp.getheader("Content-Type")), (200, "image/jpeg"))
        self.q.set_preview(1, str(self.data / "a.txt"))
        self.assertEqual(self.error("GET", "/api/queue/1/preview")[:2], (404, "api.not_found"))

    def test_preview_has_a_size_limit(self):
        self.add(1)
        self.hold_worker()
        self.q.claim()
        (self.data / "big.png").write_bytes(b"x" * 20)
        self.q.set_preview(1, str(self.data / "big.png"))
        with mock.patch.object(server, "MAX_PREVIEW", 10):
            status, code, data = self.error("GET", "/api/queue/1/preview")
        self.assertEqual((status, code), (500, "api.preview_too_large"))  # a GET has no body: not a 413
        self.assertEqual(data["error"]["params"], {"limit": 10})

    def test_preview_that_grows_after_the_size_check_is_still_too_large(self):
        """Invariant that already held: the read itself is bounded, not only the size seen by fstat."""
        self.add(1)
        self.hold_worker()
        self.q.claim()
        (self.data / "grows.png").write_bytes(b"x" * 20)
        self.q.set_preview(1, str(self.data / "grows.png"))
        real = os.fstat

        def stale(fd):
            info = real(fd)
            if stat.S_ISREG(info.st_mode) and info.st_size == 20:
                return types.SimpleNamespace(st_mode=info.st_mode, st_size=0)
            return info
        real_fdopen, asked = os.fdopen, []

        def spy(fd, *args, **kwargs):
            fh = real_fdopen(fd, *args, **kwargs)
            read = fh.read
            fh.read = lambda *size: asked.append(size) or read(*size)
            return fh
        with mock.patch.object(server, "MAX_PREVIEW", 10), mock.patch.object(server.os, "fstat", stale), \
                mock.patch.object(server.os, "fdopen", spy):
            status, code, data = self.error("GET", "/api/queue/1/preview")
        self.assertEqual(asked, [(11,)])
        self.assertEqual((status, code, data["error"]["params"]), (500, "api.preview_too_large", {"limit": 10}))

    def test_preview_path_that_cannot_be_resolved_is_not_found(self):
        """Invariant that already held: `set_preview` refuses a NUL, a damaged queue file could still carry one."""
        with mock.patch.object(self.q, "get", return_value={"preview": "a\x00.png"}):
            status, code, data = self.error("GET", "/api/queue/1/preview")
        self.assertEqual((status, code, data["error"]["params"]), (404, "api.not_found", {"path": "preview"}))

    def test_preview_that_is_a_fifo_is_not_found_and_does_not_hang(self):
        self.add(1)
        self.hold_worker()
        self.q.claim()
        fifo = self.data / "pipe.png"
        os.mkfifo(str(fifo))
        self.q.set_preview(1, str(fifo))
        status, code, data = self.error("GET", "/api/queue/1/preview")  # client timeout (10 s) if it blocks
        self.assertEqual((status, code), (404, "api.not_found"))
        self.assertEqual(data["error"]["params"], {"path": "preview"})

    def test_preview_outside_the_data_folder_or_missing_is_not_found(self):
        self.add(2)
        self.hold_worker()
        self.q.claim()
        outside = self.data.parent / "secret.png"
        outside.write_bytes(b"secret")
        self.q.set_preview(1, str(outside))
        self.assertEqual(self.error("GET", "/api/queue/1/preview")[:2], (404, "api.not_found"))
        self.q.finish(1, "done")
        self.q.claim()
        self.q.set_preview(2, str(self.data / "gone.png"))
        self.assertEqual(self.error("GET", "/api/queue/2/preview")[:2], (404, "api.not_found"))

    def test_cancel(self):
        self.add(2)
        status, data, _ = self.json("POST", "/api/queue/1/cancel", {})
        self.assertEqual((status, data["state"]), (200, "cancelled"))
        self.assertEqual(self.error("POST", "/api/queue/1/cancel", {})[:2], (409, "queue.not_cancellable"))
        self.assertEqual(self.error("POST", "/api/queue/7/cancel", {})[:2], (404, "queue.unknown"))

    def test_move(self):
        self.add(3)
        status, data, _ = self.json("POST", "/api/queue/3/move", {"to": "top"})
        self.assertEqual((status, data["id"]), (200, 3))
        self.assertEqual([e["id"] for e in self.q.list_entries(["queued"])][0:1], [1])
        self.assertEqual(self.q.next_queued()["id"], 3)
        self.assertEqual(self.error("POST", "/api/queue/3/move", {"to": "sideways"})[:2], (400, "queue.bad_move"))
        self.assertEqual(self.error("POST", "/api/queue/3/move", {"to": 1})[:2], (400, "api.bad_param"))
        self.assertEqual(self.error("POST", "/api/queue/3/move", {})[:2], (400, "api.bad_param"))
        self.q.cancel(3)
        self.assertEqual(self.error("POST", "/api/queue/3/move", {"to": "up"})[:2], (409, "queue.not_movable"))

    def test_batch_cancel_and_move(self):
        self.add(2)
        first = self.add(2)
        batch = first[0]["batch"]["id"]
        status, data, _ = self.json("POST", "/api/queue/batches/%d/move" % batch, {"to": "top"})
        self.assertEqual(status, 200)
        self.assertEqual([e["id"] for e in data["entries"]], [e["id"] for e in first])
        self.assertEqual(self.q.next_queued()["id"], first[0]["id"])
        status, data, _ = self.json("POST", "/api/queue/batches/%d/cancel" % batch, {})
        self.assertEqual((status, [e["state"] for e in data["entries"]]), (200, ["cancelled", "cancelled"]))
        self.assertEqual(self.error("POST", "/api/queue/batches/%d/cancel" % batch, {})[:2],
                         (409, "queue.not_cancellable"))
        self.assertEqual(self.error("POST", "/api/queue/batches/%d/move" % batch, {"to": "up"})[:2],
                         (409, "queue.not_movable"))
        self.assertEqual(self.error("POST", "/api/queue/batches/99/cancel", {})[:2], (404, "queue.batch_not_found"))
        self.assertEqual(self.error("POST", "/api/queue/batches/99/move", {"to": "up"})[:2],
                         (404, "queue.batch_not_found"))

    def test_pause_resume(self):
        self.assertEqual(self.json("POST", "/api/queue/pause", {})[1], {"paused": True, "changed": True})
        self.assertTrue(self.q.is_paused())
        self.assertEqual(self.json("POST", "/api/queue/pause", {})[1], {"paused": True, "changed": False})
        self.assertEqual(self.json("POST", "/api/queue/resume", {})[1], {"paused": False, "changed": True})
        self.assertFalse(self.q.is_paused())
        self.assertEqual(self.json("POST", "/api/queue/resume", {})[1], {"paused": False, "changed": False})

    def test_clear_all_or_by_field(self):
        self.q.enqueue([{"project": "a"}, {"project": "b"}, {"project": "a"}])
        data = self.json("POST", "/api/queue/clear", {"project": "a"})[1]
        self.assertEqual([e["id"] for e in data], [1, 3])
        self.assertEqual([e["id"] for e in self.q.list_entries(["queued"])], [2])
        self.assertEqual([e["id"] for e in self.json("POST", "/api/queue/clear", {})[1]], [2])
        self.assertEqual(self.error("POST", "/api/queue/clear", {"project": ["a"]})[:2], (400, "api.bad_param"))
        self.assertEqual(self.error("POST", "/api/queue/clear", {"self": 1})[:2], (400, "api.bad_param"))

    def test_clear_does_not_touch_a_running_entry(self):
        self.add(2)
        self.hold_worker()
        self.q.claim()
        self.assertEqual([e["id"] for e in self.json("POST", "/api/queue/clear", {})[1]], [2])
        self.assertEqual(self.q.get(1)["state"], "running")

    def test_a_running_entry_is_cancel_requested(self):
        self.add()
        self.hold_worker()
        self.q.claim()
        data = self.json("POST", "/api/queue/1/cancel", {})[1]
        self.assertTrue(data["cancelRequested"])


class SingleInstanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name).resolve() / "data"

    def test_a_second_holder_is_serve_already_running_with_the_url(self):
        with server.single_instance(self.data):
            self.assertTrue(server.lock_held(self.data))
            fsutil.write_json(server.state_path(self.data),
                              {"pid": 1, "port": 5, "url": "http://127.0.0.1:5", "version": "x", "startedAt": "t"})
            with self.assertRaises(GvrunError) as ctx:
                with server.single_instance(self.data, retry_s=0.05):
                    self.fail("the second instance must not start")
            self.assertEqual(ctx.exception.code, "serve.already_running")
            self.assertEqual(ctx.exception.params, {"url": "http://127.0.0.1:5"})
            self.assertEqual(server.status_for(ctx.exception.code), 409)

    def test_without_state_the_url_is_a_question_mark(self):
        with server.single_instance(self.data):
            with self.assertRaises(GvrunError) as ctx:
                with server.single_instance(self.data, retry_s=0.0):
                    pass
            self.assertEqual(ctx.exception.params, {"url": "?"})

    def test_a_raw_os_error_is_a_gvrun_error(self):
        with mock.patch.object(server.os, "open", side_effect=PermissionError(errno.EACCES, "denied")):
            with self.assertRaises(GvrunError) as ctx:
                with server.single_instance(self.data):
                    pass
        self.assertEqual(ctx.exception.code, "serve.lock_failed")
        self.assertEqual(ctx.exception.params, {"path": str(server.lock_path(self.data))})
        with mock.patch.object(server.fcntl, "flock", side_effect=OSError(errno.ENOLCK, "no locks")):
            with self.assertRaises(GvrunError) as ctx:
                with server.single_instance(self.data):
                    pass
        self.assertEqual(ctx.exception.code, "serve.lock_failed")
        self.assertNotEqual(server.status_for("serve.lock_failed"), 409)

    def test_a_failing_parent_mkdir_is_a_lock_failed_error(self):
        with mock.patch.object(Path, "mkdir", side_effect=PermissionError(errno.EACCES, "denied")):
            with self.assertRaises(GvrunError) as ctx:
                with server.single_instance(self.data):
                    pass
        self.assertEqual(ctx.exception.code, "serve.lock_failed")
        self.assertEqual(ctx.exception.params, {"path": str(server.lock_path(self.data))})

    def test_the_url_of_a_dead_server_is_not_reported(self):
        with server.single_instance(self.data):
            dead = 2 ** 22 + 12345
            with mock.patch.object(server.os, "kill", side_effect=ProcessLookupError):
                fsutil.write_json(server.state_path(self.data),
                                  {"pid": dead, "port": 5, "url": "http://127.0.0.1:5", "version": "x",
                                   "startedAt": "t"})
                with self.assertRaises(GvrunError) as ctx:
                    with server.single_instance(self.data, retry_s=0.0):
                        pass
            self.assertEqual(ctx.exception.code, "serve.already_running")
            self.assertEqual(ctx.exception.params, {"url": "?"})

    def test_a_huge_pid_in_serve_json_is_a_dead_server(self):
        with server.single_instance(self.data):
            fsutil.write_json(server.state_path(self.data),
                              {"pid": 2 ** 40, "port": 5, "url": "http://127.0.0.1:5", "version": "x",
                               "startedAt": "t"})
            with self.assertRaises(GvrunError) as ctx:
                with server.single_instance(self.data, retry_s=0.0):
                    pass
        self.assertEqual(ctx.exception.code, "serve.already_running")
        self.assertEqual(ctx.exception.params, {"url": "?"})

    def test_serve_json_is_never_readable_by_others_not_even_for_a_moment(self):
        app = server.App(queue.Queue(self.data), self.data, version="1.2")
        httpd = server.make_server(0, app)
        self.addCleanup(httpd.server_close)
        seen = []
        real_replace = os.replace

        def spy(src, dst):
            seen.append(stat.S_IMODE(os.stat(src).st_mode))
            real_replace(src, dst)
        old = os.umask(0o022)
        self.addCleanup(os.umask, old)
        with mock.patch.object(server.os, "chmod"), mock.patch.object(server.os, "replace", side_effect=spy):
            server.write_state(httpd)
        self.assertEqual(seen, [0o600])
        self.assertEqual(stat.S_IMODE(server.state_path(self.data).stat().st_mode), 0o600)

    def test_the_lock_is_released_and_never_deleted(self):
        with server.single_instance(self.data):
            pass
        self.assertTrue(server.lock_path(self.data).exists())
        self.assertFalse(server.lock_held(self.data))
        with server.single_instance(self.data):
            pass

    def test_lock_held_creates_nothing(self):
        self.assertFalse(server.lock_held(self.data))
        self.assertFalse(self.data.exists())

    def test_serve_json_is_0600_and_complete(self):
        app = server.App(queue.Queue(self.data), self.data, version="1.2")
        httpd = server.make_server(0, app)
        self.addCleanup(httpd.server_close)
        state = server.write_state(httpd)
        port = httpd.server_address[1]
        self.assertEqual(set(state), {"pid", "port", "url", "version", "startedAt"})
        self.assertEqual((state["pid"], state["port"], state["url"], state["version"]),
                         (os.getpid(), port, "http://127.0.0.1:%d" % port, "1.2"))
        path = server.state_path(self.data)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(server.read_state(self.data), state)

    def test_read_state_ignores_an_invalid_file(self):
        self.assertIsNone(server.read_state(self.data))
        self.data.mkdir(parents=True)
        for text in ("not json", "[]", '{"pid": "x", "port": 1, "url": "u"}'):
            server.state_path(self.data).write_text(text)
            self.assertIsNone(server.read_state(self.data), text)


if __name__ == "__main__":
    unittest.main()
