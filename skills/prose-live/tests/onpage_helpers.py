"""Servers, fake upstreams and HTTP helpers for the on-page tests.

Everything binds 127.0.0.1. A server started here runs in this process on a
thread, so its session.json carries no pid and onpage.py close never signals
the test process.
"""

import http.client
import json
import os
import shutil
import socket
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from helpers import GIT_ENV, PROJECT, SCRIPTS, git, run

import onpage_server  # noqa: E402

ONPAGE = SCRIPTS / "onpage.py"
ONPAGE_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "onpage"
FAST = {"keepalive": 0.3, "busy": 0.6, "quiet_away": 0.6, "poll": 0.1, "idle_exit": 3600,
        "first_byte": 3}


def request(port, method, path, body=None, headers=None, timeout=10):
    """(status, {lower name: [values]}, body bytes). Host defaults to 127.0.0.1:PORT."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    hdrs = dict(headers or {})
    if body is not None and not isinstance(body, (bytes, str)):
        body = json.dumps(body)
        hdrs.setdefault("Content-Type", "application/json")
    conn.request(method, path, body=body, headers=hdrs)
    resp = conn.getresponse()
    data = resp.read()
    out = {}
    for k, v in resp.getheaders():
        out.setdefault(k.lower(), []).append(v)
    conn.close()
    return resp.status, out, data


class QuietServer(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass  # tests drop connections on purpose


class StubUpstream:
    """A fake dev server. routes: path -> function(handler) that answers."""

    def __init__(self, routes=None):
        self.routes = dict(routes or {})
        self.hits = []
        stub = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def handle_any(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                stub.hits.append({"method": self.command, "path": self.path,
                                  "headers": {k.lower(): v for k, v in self.headers.items()},
                                  "raw_headers": list(self.headers.items()), "body": body})
                fn = stub.routes.get(self.path.split("?")[0])
                if fn is None:
                    self.send_response(404)
                    self.send_header("Content-Length", "2")
                    self.end_headers()
                    self.wfile.write(b"no")
                    return
                fn(self)

            do_GET = do_POST = do_PUT = do_HEAD = handle_any

        self.httpd = QuietServer(("127.0.0.1", 0), H)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.url = f"http://localhost:{self.port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def answer(handler, status=200, body=b"", headers=(), ctype="text/html; charset=utf-8"):
    handler.send_response(status)
    if ctype:
        handler.send_header("Content-Type", ctype)
    for k, v in headers:
        handler.send_header(k, v)
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    if handler.command != "HEAD":
        handler.wfile.write(body)


def make_project(extra=None, git_init=False):
    """A temp copy of the fixture project. Returns (TemporaryDirectory, root Path)."""
    tmp = tempfile.TemporaryDirectory(prefix="prose-onpage-test-")
    root = Path(tmp.name) / "project"
    shutil.copytree(PROJECT, root)
    for rel, text in (extra or {}).items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            p.write_bytes(text)
        else:
            p.write_text(text, encoding="utf-8")
    if git_init:
        git(root, "init", "-q")
        git(root, "add", "-A")
        git(root, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "fixture")
    return tmp, root.resolve()


class Session:
    """An in-process server for a project: proxy (upstream=URL) or static (static=PATH)."""

    def __init__(self, root, upstream=None, static=None, timing=None, narrow=375):
        self.root = Path(root)
        ui = self.root / ".prose" / "ui"
        ui.mkdir(parents=True, exist_ok=True)
        os.chmod(ui, 0o700)
        cfg = {"session": "stest", "root": str(self.root), "narrow": narrow, "medium": "docs",
               "cursor": 0, "port": 0, "ready": False}
        if upstream:
            cfg.update(mode="proxy", upstream=upstream)
        else:
            cfg.update(mode="static", static_root=str(Path(static or self.root).resolve()),
                       start="")
        if not (ui / "session.json").exists():
            onpage_server.write_json_atomic(str(ui / "session.json"), cfg)
        self.ui = ui
        self.timing = dict(onpage_server.TIMING, **(timing or FAST))
        self.start()

    def start(self):
        self.app = onpage_server.App(str(self.ui), timing=self.timing, in_process=True).start()
        self.port = self.app.port
        self.thread = threading.Thread(target=self.app.serve_forever, daemon=True)
        self.thread.start()
        self.page = self.app.page_token
        self.agent = self.app.agent_token
        self.origin = f"http://127.0.0.1:{self.port}"

    def stop(self):
        if not self.app.closing:
            self.app.shutdown("test over", abandon=False)
        self.app.httpd.shutdown()
        self.thread.join(timeout=5)

    # requests

    def get(self, path, headers=None, **kw):
        return request(self.port, "GET", path, headers=headers, **kw)

    def page_get(self, path, headers=None):
        h = {"X-Prose-Page": self.page}
        h.update(headers or {})
        return request(self.port, "GET", path, headers=h)

    def event(self, ev, headers=None):
        h = {"X-Prose-Page": self.page, "Origin": self.origin}
        h.update(headers or {})
        status, hdrs, body = request(self.port, "POST", "/__prose/event", ev, h)
        return status, json.loads(body or b"{}")

    def page_post(self, path, body):
        h = {"X-Prose-Page": self.page, "Origin": self.origin}
        status, hdrs, data = request(self.port, "POST", path, body, h, timeout=30)
        return status, json.loads(data or b"{}")

    def agent_get(self, path, timeout=30):
        status, hdrs, body = request(self.port, "GET", path, headers={"X-Prose-Agent": self.agent},
                                     timeout=timeout)
        return status, json.loads(body or b"{}")

    def agent_post(self, msg):
        status, hdrs, body = request(self.port, "POST", "/__prose/agent/post", msg,
                                     {"X-Prose-Agent": self.agent})
        return status, json.loads(body or b"{}")

    def take(self, after=0, wait=1):
        return self.agent_get(f"/__prose/agent/take?after={after}&wait={wait}")[1]

    def overview(self):
        return self.agent_get("/__prose/agent/overview")[1]

    def cli(self, *args, stdin=""):
        out, err, code = run(ONPAGE, *args, cwd=self.root, stdin=stdin)
        data = json.loads(out) if out.strip() else None
        errj = json.loads(err.strip().splitlines()[-1]) if err.strip() else None
        return code, data, errj


def ask(sess, text="Create your account", pid="p1", count=3, mode="bench", prompt="",
        extra=None):
    pick = {"id": pid, "text": text, "page": {"url": f"{sess.origin}/signup", "lang": "en"}}
    pick.update(extra or {})
    return sess.event({"type": "ask", "pick": pick, "mode": mode, "prompt": prompt,
                       "count": count})


class FeedReader:
    """Reads an SSE feed on a thread and collects (event name, data) frames."""

    def __init__(self, port, token):
        self.frames = []
        self.comments = 0
        self.closed = threading.Event()
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        self.sock.sendall((f"GET /__prose/feed?k={token} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                           "Accept: text/event-stream\r\n\r\n").encode())
        self.status = None
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        buf = b""
        try:
            while True:
                d = self.sock.recv(65536)
                if not d:
                    break
                buf += d
                if self.status is None and b"\r\n\r\n" in buf:
                    head, buf = buf.split(b"\r\n\r\n", 1)
                    self.status = int(head.split(b" ")[1])
                while self.status is not None and b"\n\n" in buf:
                    frame, buf = buf.split(b"\n\n", 1)
                    name, data = None, []
                    for line in frame.decode("utf-8").split("\n"):
                        if line.startswith(":"):
                            self.comments += 1
                        elif line.startswith("event: "):
                            name = line[7:]
                        elif line.startswith("data: "):
                            data.append(line[6:])
                    if name:
                        self.frames.append((name, json.loads("\n".join(data))))
        except OSError:
            pass
        self.closed.set()

    def wait_for(self, pred, timeout=5):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for f in list(self.frames):
                if pred(f):
                    return f
            time.sleep(0.02)
        return None

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def kill_session_server(root):
    """Stop a subprocess server a CLI test started, if it is still running."""
    sess = onpage_server.read_json(str(Path(root) / ".prose" / "ui" / "session.json"))
    if sess and isinstance(sess.get("pid"), int) and sess["pid"] != os.getpid():
        try:
            os.kill(sess["pid"], 9)
        except OSError:
            pass


__all__ = ["request", "StubUpstream", "answer", "make_project", "Session", "ask",
           "FeedReader", "kill_session_server", "ONPAGE", "ONPAGE_FIXTURES", "FAST",
           "GIT_ENV", "run"]
