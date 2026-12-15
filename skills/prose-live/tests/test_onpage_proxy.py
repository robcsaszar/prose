"""The pass-through proxy: HTML injection, encodings, streaming, headers, upgrades, refusals."""

import contextlib
import gzip
import http.client
import io
import json
import os
import socket
import threading
import time
import unittest
import zlib

from onpage_helpers import Session, StubUpstream, answer, make_project, request

import onpage  # noqa: E402
import onpage_server  # noqa: E402

TAG = b'src="/__prose/onpage.js"'
DOC = {"Sec-Fetch-Dest": "document", "Accept": "text/html"}


class Proxy(unittest.TestCase):

    def setUp(self):
        self.gate = threading.Event()
        self.up = StubUpstream()
        self.tmp, self.root = make_project()
        self.s = Session(self.root, upstream=self.up.url + "/")

    def tearDown(self):
        self.gate.set()
        self.s.stop()
        self.up.close()
        self.tmp.cleanup()

    def route(self, path, fn):
        self.up.routes[path] = fn

    def html(self, path, body, headers=(), **kw):
        self.route(path, lambda h: answer(h, body=body, headers=headers, **kw))

    def test_injection_points(self):
        self.html("/head", b"<html><head><title>t</title></head><body><p>x</p></body></html>")
        self.html("/nohead", b"<html><body class='a'><p>x</p></body></html>")
        self.html("/neither", b"<p>just a fragment of a page</p>")
        _, _, body = request(self.s.port, "GET", "/head", headers=DOC)
        self.assertEqual(body.count(TAG), 1)
        self.assertLess(body.index(TAG), body.index(b"</head>"))
        self.assertGreater(body.index(TAG), body.index(b"<title>"))
        _, _, body = request(self.s.port, "GET", "/nohead", headers=DOC)
        self.assertEqual(body.count(TAG), 1)
        self.assertGreater(body.index(TAG), body.index(b"<body class='a'>"))
        self.assertLess(body.index(TAG), body.index(b"<p>"))
        _, _, body = request(self.s.port, "GET", "/neither", headers=DOC)
        self.assertTrue(body.startswith(b"<p>just a fragment of a page</p><script "))

    def test_utf16_is_passed_unchanged(self):
        data = "<html><head></head><body>x</body></html>".encode("utf-16")
        self.html("/u16", data)
        _, _, body = request(self.s.port, "GET", "/u16", headers=DOC)
        self.assertEqual(body, data)
        self.assertEqual(self.s.overview()["html_not_rewritten"], {"utf-16": 1})

    def test_gzip_deflate_and_br(self):
        page = b"<html><head><title>z</title></head><body>" + b"words " * 500 + b"</body></html>"
        self.html("/gz", gzip.compress(page), headers=[("Content-Encoding", "gzip")])
        self.html("/zl", zlib.compress(page), headers=[("Content-Encoding", "deflate")])
        self.html("/br", b"\x8b\x00fake-brotli", headers=[("Content-Encoding", "br")])
        for path in ("/gz", "/zl"):
            st, h, body = request(self.s.port, "GET", path, headers=dict(DOC, **{"Accept-Encoding": "br, gzip"}))
            self.assertEqual(st, 200)
            self.assertNotIn("content-encoding", h)
            self.assertEqual(int(h["content-length"][0]), len(body))
            self.assertEqual(body.count(TAG), 1)
            self.assertIn(b"words words", body)
        hit = [x for x in self.up.hits if x["path"] == "/gz"][0]
        self.assertEqual(hit["headers"]["accept-encoding"], "gzip, identity")
        st, h, body = request(self.s.port, "GET", "/br", headers=DOC)
        self.assertEqual(body, b"\x8b\x00fake-brotli")
        self.assertEqual(h["content-encoding"], ["br"])
        self.assertEqual(self.s.overview()["html_not_rewritten"], {"content-encoding br": 1})

    def test_streaming_html_sends_the_head_early(self):
        gate = self.gate

        def slow(h):
            h.send_response(200)
            h.send_header("Content-Type", "text/html")
            h.send_header("Transfer-Encoding", "chunked")
            h.end_headers()
            head = b"<html><head><title>s</title></head><body>"
            h.wfile.write(b"%x\r\n%s\r\n" % (len(head), head))
            h.wfile.flush()
            gate.wait(5)
            rest = b"<p>late</p></body></html>"
            h.wfile.write(b"%x\r\n%s\r\n0\r\n\r\n" % (len(rest), rest))
            h.wfile.flush()

        self.route("/slow", slow)
        conn = http.client.HTTPConnection("127.0.0.1", self.s.port, timeout=5)
        conn.request("GET", "/slow", headers=DOC)
        resp = conn.getresponse()
        first = b""
        while b"</head>" not in first:
            first += resp.read1(65536)
        self.assertFalse(gate.is_set())
        self.assertIn(TAG, first)
        gate.set()
        rest = resp.read()
        self.assertIn(b"<p>late</p>", rest)
        conn.close()

    def test_fragments_and_binaries_pass_through(self):
        self.html("/frag", b"<html><head></head><body>part</body></html>")
        blob = os.urandom(5 * 1024 * 1024)
        self.route("/blob", lambda h: answer(h, body=blob, ctype="application/octet-stream"))
        self.route("/data.json", lambda h: answer(h, body=b'{"a": 1}', ctype="application/json"))
        png = b"\x89PNG\r\n\x1a\n" + os.urandom(2000)
        self.route("/i.png", lambda h: answer(h, body=png, ctype="image/png"))

        self.route("/echo", lambda h: answer(h, body=b"ok", ctype="text/plain"))
        _, _, body = request(self.s.port, "GET", "/frag", headers={"Sec-Fetch-Dest": "empty",
                                                                   "Accept": "text/html"})
        self.assertNotIn(TAG, body)
        self.assertEqual(request(self.s.port, "GET", "/blob")[2], blob)
        self.assertEqual(request(self.s.port, "GET", "/data.json")[2], b'{"a": 1}')
        self.assertEqual(request(self.s.port, "GET", "/i.png")[2], png)
        payload = b"name=a%20b&x=\xff\x00"
        request(self.s.port, "POST", "/echo?q=1&r=%20", payload,
                {"Content-Type": "application/x-www-form-urlencoded"})
        hit = self.up.hits[-1]
        self.assertEqual(hit["path"], "/echo?q=1&r=%20")
        self.assertEqual(hit["body"], payload)

    def test_event_stream_is_flushed(self):
        gate = self.gate

        def sse(h):
            h.send_response(200)
            h.send_header("Content-Type", "text/event-stream")
            h.end_headers()
            h.wfile.write(b"data: first\n\n")
            h.wfile.flush()
            gate.wait(5)
            h.close_connection = True

        self.route("/hmr", sse)
        conn = http.client.HTTPConnection("127.0.0.1", self.s.port, timeout=5)
        conn.request("GET", "/hmr", headers={"Accept": "text/event-stream"})
        resp = conn.getresponse()
        got = resp.read1(65536)
        self.assertIn(b"data: first", got)
        self.assertFalse(gate.is_set())
        gate.set()
        conn.close()

    def test_header_rewrites(self):
        up = self.up.url

        def redirect(h):
            answer(h, status=302, body=b"", ctype=None,
                   headers=[("Location", f"{up}/after?x=1"),
                            ("Set-Cookie", "sid=1; Path=/; Domain=localhost; HttpOnly"),
                            ("Set-Cookie", "other=2; Path=/"),
                            ("Keep-Alive", "timeout=5"), ("X-App", "kept")])

        self.route("/login", redirect)
        mine = f"http://127.0.0.1:{self.s.port}"
        st, h, _ = request(self.s.port, "GET", "/login",
                           headers={"Origin": mine, "Referer": mine + "/signup?a=1",
                                    "Proxy-Authorization": "Basic x", "X-Prose-Page": "t",
                                    "Te": "trailers"})
        self.assertEqual(st, 302)
        self.assertEqual(h["location"], [f"{mine}/after?x=1"])
        self.assertEqual(h["set-cookie"], ["sid=1; Path=/; HttpOnly", "other=2; Path=/"])
        self.assertNotIn("keep-alive", h)
        self.assertEqual(h["x-app"], ["kept"])
        hit = self.up.hits[-1]["headers"]
        self.assertEqual(hit["host"], f"localhost:{self.up.port}")
        self.assertEqual(hit["origin"], up)
        self.assertEqual(hit["referer"], up + "/signup?a=1")
        for gone in ("proxy-authorization", "x-prose-page", "te"):
            self.assertNotIn(gone, hit)

    def test_document_cache_headers(self):
        self.html("/c", b"<html><head></head><body>c</body></html>",
                  headers=[("ETag", '"abc"'), ("Last-Modified", "Mon, 01 Jan 2024 00:00:00 GMT"),
                           ("Cache-Control", "max-age=600")])
        st, h, body = request(self.s.port, "GET", "/c",
                              headers=dict(DOC, **{"If-None-Match": '"abc"',
                                                   "If-Modified-Since": "Mon, 01 Jan 2024 00:00:00 GMT"}))
        self.assertEqual(st, 200)
        self.assertNotIn("etag", h)
        self.assertNotIn("last-modified", h)
        self.assertEqual(h["cache-control"], ["no-store"])
        hit = self.up.hits[-1]["headers"]
        self.assertNotIn("if-none-match", hit)
        self.assertNotIn("if-modified-since", hit)

    def test_frame_protections_only_for_same_origin_iframes(self):
        self.html("/f", b"<html><head></head><body>f</body></html>",
                  headers=[("X-Frame-Options", "DENY"),
                           ("Content-Security-Policy", "frame-ancestors 'none'")])
        _, h, _ = request(self.s.port, "GET", "/f", headers=DOC)
        self.assertEqual(h["x-frame-options"], ["DENY"])
        self.assertEqual(h["content-security-policy"], ["frame-ancestors 'none'"])
        _, h, _ = request(self.s.port, "GET", "/f",
                          headers={"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Site": "same-origin"})
        self.assertEqual(h["x-frame-options"], ["SAMEORIGIN"])
        self.assertEqual(h["content-security-policy"], ["frame-ancestors 'self'"])
        _, h, _ = request(self.s.port, "GET", "/f",
                          headers={"Sec-Fetch-Dest": "iframe", "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(h["x-frame-options"], ["DENY"])


class Upgrade(unittest.TestCase):

    def test_websocket_tunnel_both_ways(self):
        lsock = socket.socket()
        lsock.bind(("127.0.0.1", 0))
        lsock.listen(1)
        port = lsock.getsockname()[1]
        seen = {}

        def upstream():
            c, _ = lsock.accept()
            buf = b""
            while b"\r\n\r\n" not in buf:
                buf += c.recv(4096)
            seen["head"] = buf.decode("latin-1")
            c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                      b"Connection: Upgrade\r\n\r\n")
            while True:
                d = c.recv(4096)
                if not d:
                    break
                c.sendall(b"echo:" + d)
            seen["closed"] = True
            c.close()

        t = threading.Thread(target=upstream, daemon=True)
        t.start()
        tmp, root = make_project()
        s = Session(root, upstream=f"http://localhost:{port}/")
        try:
            c = socket.create_connection(("127.0.0.1", s.port), timeout=5)
            c.sendall((f"GET /hmr HTTP/1.1\r\nHost: localhost:{s.port}\r\nUpgrade: websocket\r\n"
                       f"Connection: Upgrade\r\nOrigin: http://localhost:{s.port}\r\n"
                       "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                       "Sec-WebSocket-Version: 13\r\n\r\n").encode())
            buf = b""
            while b"\r\n\r\n" not in buf:
                buf += c.recv(4096)
            self.assertTrue(buf.startswith(b"HTTP/1.1 101"))
            self.assertIn(f"Host: localhost:{port}", seen["head"])
            self.assertIn(f"Origin: http://localhost:{port}", seen["head"])
            c.sendall(b"hello")
            got = b""
            while b"echo:hello" not in got:
                got += c.recv(4096)
            c.sendall(b"again")
            got = b""
            while b"echo:again" not in got:
                got += c.recv(4096)
            c.shutdown(socket.SHUT_WR)
            t.join(timeout=5)
            self.assertTrue(seen.get("closed"))
            self.assertEqual(c.recv(4096), b"")
            c.close()
        finally:
            s.stop()
            lsock.close()
            tmp.cleanup()


class UpstreamDown(unittest.TestCase):

    def test_retry_page_and_plain_502(self):
        free = socket.socket()
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
        free.close()
        tmp, root = make_project()
        s = Session(root, upstream=f"http://localhost:{port}/")
        try:
            st, h, body = request(s.port, "GET", "/", headers=DOC)
            self.assertEqual(st, 502)
            self.assertIn(TAG, body)
            self.assertIn(b"is not answering", body)
            st, h, body = request(s.port, "GET", "/app.js", headers={"Sec-Fetch-Dest": "script"})
            self.assertEqual(st, 502)
            self.assertNotIn(TAG, body)
            self.assertTrue(h["content-type"][0].startswith("text/plain"))
        finally:
            s.stop()
            tmp.cleanup()


class OpenRefusesNonLoopback(unittest.TestCase):

    def run_open(self, url, fake=None):
        tmp, root = make_project()
        out, err = io.StringIO(), io.StringIO()
        real = socket.getaddrinfo

        def patched(host, *a, **kw):
            if fake and host in fake:
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (fake[host], 80))]
            if host in ("localhost", "127.0.0.1", "::1") or host[:1].isdigit():
                return real(host, *a, **kw)
            raise AssertionError(f"test tried to resolve {host}")

        cwd = os.getcwd()
        try:
            os.chdir(root)
            socket.getaddrinfo = patched
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = onpage.main(["open", "--url", url, "--no-browser"])
        finally:
            socket.getaddrinfo = real
            os.chdir(cwd)
            tmp.cleanup()
        return code, err.getvalue()

    def test_refusals(self):
        code, err = self.run_open("http://example.com/", {"example.com": "93.184.216.34"})
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(err)["error"], "upstream_not_loopback")
        code, err = self.run_open("http://10.0.0.5:3000/")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(err)["error"], "upstream_not_loopback")
        code, err = self.run_open("http://dev.internal:5173/", {"dev.internal": "192.168.1.20"})
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(err)["error"], "upstream_not_loopback")

    def test_loopback_names_are_accepted(self):
        real = socket.getaddrinfo
        try:
            socket.getaddrinfo = lambda host, *a, **kw: [
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]
            self.assertEqual(onpage_server.loopback_addresses("app.test", 80), ["127.0.0.1"])
        finally:
            socket.getaddrinfo = real
        self.assertTrue(onpage_server.loopback_addresses("127.0.0.1", 80))


if __name__ == "__main__":
    unittest.main()
