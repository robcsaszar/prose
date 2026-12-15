"""onpage.py as a program: open, resume, take, info, trail, close, and the exit codes."""

import json
import os
import shutil
import socket
import time
import unittest

from helpers import HAS_GIT
from onpage_helpers import (ONPAGE, ONPAGE_FIXTURES, StubUpstream, answer, kill_session_server,
                            make_project, request, run)

import onpage_server  # noqa: E402


def cli(root, *args, stdin=""):
    out, err, code = run(ONPAGE, *args, cwd=root, stdin=stdin)
    data = json.loads(out) if out.strip() else None
    errj = json.loads(err.strip().splitlines()[-1]) if err.strip() else None
    return code, data, errj


def session(root):
    return onpage_server.read_json(str(root / ".prose" / "ui" / "session.json"))


def pid_gone(pid, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            os.kill(pid, 0)
        except OSError:
            return True
        time.sleep(0.05)
    return False


class Cli(unittest.TestCase):

    def setUp(self):
        self.tmp, self.root = make_project(git_init=HAS_GIT)
        shutil.copytree(ONPAGE_FIXTURES / "site", self.root / "site")

    def tearDown(self):
        kill_session_server(self.root)
        self.tmp.cleanup()

    def test_exit_codes_without_a_session(self):
        code, _, err = cli(self.root, "take", "--wait", "1")
        self.assertEqual((code, err["error"]), (3, "no_session"))
        code, _, err = cli(self.root, "nonsense")
        self.assertEqual((code, err["error"]), (2, "usage"))
        code, _, err = cli(self.root, "open")
        self.assertEqual(code, 2)
        code, _, err = cli(self.root, "open", "--url", "http://localhost:1/", "--static", "site")
        self.assertEqual(code, 2)
        code, _, err = cli(self.root, "open", "--static", "../", "--no-browser")
        self.assertEqual((code, err["error"]), (1, "static_outside_project"))
        code, _, err = cli(self.root, "open", "--static", "site", "--narrow", "100")
        self.assertEqual(code, 2)
        free = socket.socket()
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
        free.close()
        code, _, err = cli(self.root, "open", "--url", f"http://localhost:{port}/", "--no-browser")
        self.assertEqual((code, err["error"]), (1, "upstream_unreachable"))
        self.assertIsNone(session(self.root))

    def test_static_session_lifecycle(self):
        code, out, err = cli(self.root, "open", "--static", "site", "--no-browser")
        self.assertEqual(code, 0, err)
        self.assertEqual(out["mode"], "static")
        self.assertFalse(out["resumed"])
        self.assertTrue(out["url"].startswith(f"http://localhost:{out['port']}/"))
        if HAS_GIT:
            self.assertEqual(out["gitignore_advice"], "add .prose/ui/ to .gitignore")
        sess = session(self.root)
        self.assertIsInstance(sess["pid"], int)
        self.assertEqual(os.stat(self.root / ".prose" / "ui").st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(self.root / ".prose" / "ui" / "session.json").st_mode & 0o777,
                         0o600)
        st, _, body = request(out["port"], "GET", "/", headers={"Sec-Fetch-Dest": "document"})
        self.assertEqual(st, 200)
        self.assertIn(b"/__prose/onpage.js", body)

        code, again, err = cli(self.root, "open", "--static", "site", "--no-browser")
        self.assertEqual(code, 0, err)
        self.assertTrue(again["resumed"])
        self.assertEqual(again["port"], out["port"])
        code, _, err = cli(self.root, "open", "--static", "site/about", "--no-browser")
        self.assertEqual((code, err["error"]), (1, "session_running"))
        code, _, err = cli(self.root, "open", "--static", "site", "--port", str(out["port"]))
        self.assertEqual(code, 0)

        code, quiet, err = cli(self.root, "take", "--wait", "1")
        self.assertEqual((code, quiet["status"]), (0, "quiet"))
        code, _, err = cli(self.root, "take", "--wait", "0")
        self.assertEqual(code, 2)
        k = body.decode("utf-8").split('data-prose-k="')[1].split('"')[0]
        self.assertEqual(k, sess["page_token"])
        origin = f"http://localhost:{out['port']}"
        st, _, data = request(out["port"], "POST", "/__prose/event",
                              {"type": "ask", "mode": "bench", "count": 3, "prompt": "",
                               "pick": {"id": "p1", "text": "Welcome to the notebook"}},
                              {"X-Prose-Page": k, "Origin": origin, "Host": f"localhost:{out['port']}"})
        self.assertEqual(st, 200, data)
        code, got, err = cli(self.root, "take", "--wait", "2")
        self.assertEqual(code, 0, err)
        self.assertEqual(got["event"]["type"], "ask")
        self.assertTrue(any("bench --pick p1" in t for t in got["then"]))
        self.assertEqual(session(self.root)["cursor"], got["event"]["seq"])
        code, info, err = cli(self.root, "info")
        self.assertEqual(code, 0, err)
        self.assertEqual(info["picks"][0]["phase"], "writing")
        self.assertIn("bench --pick p1", info["next"])
        code, trail, err = cli(self.root, "trail", "--tail", "5")
        self.assertEqual(code, 0, err)
        self.assertTrue(any(e.get("kind") == "cli" and e.get("command") == "take"
                            for e in trail["entries"]), trail["entries"])

        code, closed, err = cli(self.root, "close")
        self.assertEqual(code, 0, err)
        self.assertTrue(pid_gone(sess["pid"]))
        self.assertEqual(closed["abandoned"], [])
        self.assertTrue((self.root / closed["history"]).exists())
        self.assertIsNone(session(self.root))
        code, _, err = cli(self.root, "close")
        self.assertEqual((code, err["error"]), (3, "no_session"))
        code, trail, err = cli(self.root, "trail", "--session", closed["closed"])
        self.assertEqual(code, 0, err)

    def test_proxy_open_and_restart_resumes(self):
        up = StubUpstream({"/": lambda h: answer(h, body=b"<html><head></head><body>hi</body></html>")})
        try:
            code, out, err = cli(self.root, "open", "--url", up.url + "/", "--no-browser")
            self.assertEqual(code, 0, err)
            self.assertEqual(out["upstream"], up.url + "/")
            st, _, body = request(out["port"], "GET", "/", headers={"Sec-Fetch-Dest": "document"})
            self.assertIn(b"/__prose/onpage.js", body)
            sess = session(self.root)
            os.kill(sess["pid"], 9)
            self.assertTrue(pid_gone(sess["pid"]))
            code, again, err = cli(self.root, "open", "--url", up.url + "/", "--no-browser")
            self.assertEqual(code, 0, err)
            self.assertEqual(again["session"], out["session"])
            self.assertEqual(again["port"], out["port"])
            code, _, err = cli(self.root, "close")
            self.assertEqual(code, 0, err)
        finally:
            up.close()

    def test_port_in_use(self):
        busy = socket.socket()
        busy.bind(("127.0.0.1", 0))
        busy.listen(1)
        try:
            code, _, err = cli(self.root, "open", "--static", "site", "--no-browser",
                               "--port", str(busy.getsockname()[1]))
            self.assertEqual((code, err["error"]), (1, "port_in_use"))
        finally:
            busy.close()


if __name__ == "__main__":
    unittest.main()
