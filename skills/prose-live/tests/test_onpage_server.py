"""onpage_server.py: tokens, Host and Origin checks, limits, the feed, static mode, shutdown."""

import json
import os
import shutil
import socket
import threading
import time
import unittest
from pathlib import Path

from onpage_helpers import (FeedReader, ONPAGE_FIXTURES, Session, StubUpstream, answer,
                            make_project, request)

PAGE_ROUTES = [("GET", "/__prose/feed"), ("POST", "/__prose/event"), ("POST", "/__prose/locate"),
               ("POST", "/__prose/scan"), ("GET", "/__prose/profile"),
               ("GET", "/__prose/rule?id=sold:promo")]
AGENT_ROUTES = [("GET", "/__prose/agent/take?after=0&wait=0"), ("POST", "/__prose/agent/post"),
                ("GET", "/__prose/agent/overview"), ("POST", "/__prose/agent/shutdown")]


class StaticServer(unittest.TestCase):

    def setUp(self):
        self.tmp, self.root = make_project()
        shutil.copytree(ONPAGE_FIXTURES / "site", self.root / "site")
        self.s = Session(self.root, static=self.root / "site")

    def tearDown(self):
        self.s.stop()
        self.tmp.cleanup()

    def test_tokens_on_every_route(self):
        s = self.s
        origin = {"Origin": s.origin}
        for method, path in PAGE_ROUTES + AGENT_ROUTES:
            body = {} if method == "POST" else None
            agent_route = path.startswith("/__prose/agent/")
            st, _, _ = request(s.port, method, path, body, origin if not agent_route else None)
            self.assertEqual(st, 401, (path, "no token"))
            hdr = "X-Prose-Agent" if agent_route else "X-Prose-Page"
            h = {hdr: "wrong"}
            if not agent_route:
                h.update(origin)
            st, _, _ = request(s.port, method, path, body, h)
            self.assertEqual(st, 401, (path, "wrong token"))
            # the other side's token is refused with 403
            h = {"X-Prose-Page": s.page} if agent_route else {"X-Prose-Agent": s.agent}
            if not agent_route:
                h.update(origin)
            st, _, _ = request(s.port, method, path, body, h)
            self.assertEqual(st, 403, (path, "other token"))
        st, _, _ = request(s.port, "GET", f"/__prose/agent/overview?k={s.page}")
        self.assertEqual(st, 403)

    def test_host_header(self):
        s = self.s
        st, _, _ = request(s.port, "GET", "/", headers={"Host": f"evil.test:{s.port}"})
        self.assertEqual(st, 421)
        st, _, _ = request(s.port, "GET", "/__prose/profile",
                           headers={"Host": f"evil.test:{s.port}", "X-Prose-Page": s.page})
        self.assertEqual(st, 421)
        for host in (f"localhost:{s.port}", f"127.0.0.1:{s.port}"):
            st, _, _ = request(s.port, "GET", "/", headers={"Host": host})
            self.assertEqual(st, 200, host)

    def test_origin_preflight_and_no_cors(self):
        s = self.s
        ev = {"type": "end"}
        st, _ = s.event(ev, {"Origin": "http://evil.test"})
        self.assertEqual(st, 403)
        st, hdrs, _ = request(s.port, "POST", "/__prose/event", ev, {"X-Prose-Page": s.page})
        self.assertEqual(st, 403)
        st, hdrs, _ = request(s.port, "OPTIONS", "/__prose/event",
                              headers={"Origin": "http://evil.test",
                                       "Access-Control-Request-Method": "POST"})
        self.assertEqual(st, 405)
        seen = [hdrs]
        for method, path in PAGE_ROUTES[1:]:
            seen.append(request(s.port, method, path, {} if method == "POST" else None,
                                {"X-Prose-Page": s.page, "Origin": s.origin})[1])
        seen.append(request(s.port, "GET", "/")[1])
        for h in seen:
            self.assertNotIn("access-control-allow-origin", h)

    def test_body_limits_and_validation(self):
        s = self.s
        h = {"X-Prose-Page": s.page, "Origin": s.origin, "Content-Type": "application/json"}
        big = json.dumps({"type": "end", "x": "a" * (70 * 1024)})
        st, _, _ = request(s.port, "POST", "/__prose/event", big, h)
        self.assertEqual(st, 413)
        st, _, body = request(s.port, "POST", "/__prose/event", "not json", h)
        self.assertEqual(st, 400)
        st, data = s.event({"type": "nope"})
        self.assertEqual((st, data["error"]), (400, "invalid_event"))
        st, data = s.event({"type": "end", "extra": 1})
        self.assertEqual(st, 400)
        self.assertIn("unknown field", data["message"])
        st, data = s.event({"type": "cancel", "pick": 7})
        self.assertEqual(st, 400)
        # announce a body over the scan limit; the server answers before reading it
        c = socket.create_connection(("127.0.0.1", s.port), timeout=5)
        c.sendall((f"POST /__prose/scan HTTP/1.1\r\nHost: 127.0.0.1:{s.port}\r\n"
                   f"X-Prose-Page: {s.page}\r\nOrigin: {s.origin}\r\n"
                   "Content-Type: application/json\r\nContent-Length: 600000\r\n\r\n").encode())
        self.assertTrue(c.recv(4096).startswith(b"HTTP/1.1 413"))
        c.close()

    def test_feed_snapshot_messages_and_keepalive(self):
        s = self.s
        feed = FeedReader(s.port, s.page)
        try:
            first = feed.wait_for(lambda f: True)
            self.assertEqual(first[0], "state")
            for key in ("session", "presence", "picks", "proposals", "trials", "hits",
                        "keep_once", "profile"):
                self.assertIn(key, first[1])
            st, _ = s.agent_post({"type": "say", "pick": None, "text": "Hello from the agent",
                                  "level": "info"})
            self.assertEqual(st, 200)
            msg = feed.wait_for(lambda f: f[0] == "message")
            self.assertEqual(msg[1]["type"], "say")
            self.assertEqual(msg[1]["text"], "Hello from the agent")
            self.assertIn("seq", msg[1])
            self.assertIn("at", msg[1])
            self.assertEqual(len([f for f in feed.frames if f[0] == "message"]), 1)
            deadline = time.monotonic() + 3
            while feed.comments == 0 and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertGreater(feed.comments, 0)
        finally:
            feed.close()

    def test_static_files_and_index(self):
        s = self.s
        st, h, body = request(s.port, "GET", "/", headers={"Sec-Fetch-Dest": "document"})
        self.assertEqual(st, 200)
        self.assertEqual(body.count(b'src="/__prose/onpage.js"'), 1)
        self.assertEqual(h["cache-control"], ["no-store"])
        st, h, body = request(s.port, "GET", "/about/", headers={"Accept": "text/html"})
        self.assertEqual(st, 200)
        self.assertIn(b"Notes stay on your machine.", body)
        self.assertIn(b"/__prose/onpage.js", body)
        st, h, body = request(s.port, "GET", "/style.css")
        self.assertEqual(body, (ONPAGE_FIXTURES / "site" / "style.css").read_bytes())
        self.assertTrue(h["content-type"][0].startswith("text/css"))
        st, h, body = request(s.port, "GET", "/", headers={"Sec-Fetch-Dest": "empty"})
        self.assertNotIn(b"/__prose/onpage.js", body)
        st, _, _ = request(s.port, "GET", "/about")
        self.assertEqual(st, 301)
        st, _, _ = request(s.port, "GET", "/missing.html")
        self.assertEqual(st, 404)

    def test_static_refuses_escapes(self):
        s = self.s
        outside = Path(self.tmp.name) / "secret.txt"
        outside.write_text("secret\n", encoding="utf-8")
        os.symlink(outside, self.root / "site" / "link.txt")
        for path in ("/../README.md", "/%2e%2e/README.md", "/about/%2E%2E/%2e%2e/README.md",
                     "//etc/passwd", "/link.txt", "/a%00b"):
            st, _, body = request(s.port, "GET", path)
            # newer http.server collapses a leading '//' itself; inside the root that is a 404
            self.assertIn(st, (403, 404) if path.startswith("//") else (403,), path)
            self.assertNotIn(b"secret", body)
            self.assertNotIn(b"root:", body)

    def test_source_changed_after_edit(self):
        s = self.s
        feed = FeedReader(s.port, s.page)
        try:
            request(s.port, "GET", "/about/", headers={"Sec-Fetch-Dest": "document"})
            page = self.root / "site" / "about" / "index.html"
            time.sleep(0.2)
            st = page.stat()
            os.utime(page, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))
            msg = feed.wait_for(lambda f: f[0] == "message" and f[1]["type"] == "source-changed")
            self.assertIsNotNone(msg)
            self.assertEqual(msg[1]["path"], "/about/")
        finally:
            feed.close()

    def test_assets_are_not_cached(self):
        s = self.s
        for name in ("onpage.js", "onpage.css"):
            st, h, _ = request(s.port, "GET", f"/__prose/{name}")
            self.assertIn(st, (200, 404))
            self.assertEqual(h["cache-control"], ["no-store"])

    def test_shutdown_ends_feeds_and_long_polls(self):
        s = self.s
        feed = FeedReader(s.port, s.page)
        result = {}

        def poll():
            result["take"] = s.take(after=0, wait=20)

        t = threading.Thread(target=poll)
        t.start()
        time.sleep(0.3)
        st, data = request(s.port, "POST", "/__prose/agent/shutdown", {"reason": "test"},
                           {"X-Prose-Agent": s.agent})[0], None
        self.assertEqual(st, 200)
        t.join(timeout=5)
        self.assertEqual(result["take"]["status"], "closed")
        ended = feed.wait_for(lambda f: f[0] == "message" and f[1]["type"] == "ended")
        self.assertIsNotNone(ended)
        self.assertTrue(feed.closed.wait(5))
        feed.close()
        s.thread.join(timeout=5)
        self.assertFalse(s.thread.is_alive())


class ProxyRoutesStayLocal(unittest.TestCase):

    def test_prose_paths_never_reach_upstream(self):
        up = StubUpstream({"/": lambda h: answer(h, body=b"<html><head></head><body>x</body></html>")})
        tmp, root = make_project()
        s = Session(root, upstream=up.url + "/")
        try:
            for path in ("/__prose/onpage.js", "/__prose/onpage.css", "/__prose/feed",
                         "/__prose/nothing", "/__prose", "/__prose/agent/take"):
                request(s.port, "GET", path)
            request(s.port, "POST", "/__prose/event", {"type": "end"})
            self.assertEqual(up.hits, [])
            st, _, body = request(s.port, "GET", "/", headers={"Accept": "text/html"})
            self.assertEqual(st, 200)
            self.assertEqual(len(up.hits), 1)
        finally:
            s.stop()
            up.close()
            tmp.cleanup()


class ProfileRoute(unittest.TestCase):
    """GET /__prose/profile: the voice data the Voice tab and the Glance tab draw from."""

    VOICE = Path(__file__).resolve().parent / "fixtures" / "voice"

    def serve(self, profile=None):
        extra = {".prose/voice.md": (self.VOICE / profile).read_text(encoding="utf-8")} if profile else None
        self.tmp, self.root = make_project(extra)
        self.s = Session(self.root, static=self.root)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.s.stop)
        return self.s

    def test_profile_carries_what_the_glance_shows(self):
        s = self.serve("example.md")
        st, hdrs, body = s.page_get("/__prose/profile")
        self.assertEqual(st, 200)
        self.assertTrue(hdrs["content-type"][0].startswith("application/json"))
        d = json.loads(body)
        self.assertTrue(d["exists"])
        self.assertEqual(d["problems"], [])
        self.assertTrue(d["samples"].startswith("4 pieces"))
        self.assertEqual(d["calibrated"], "2026-11-02")
        self.assertEqual([t["rule"] for t in d["traits"]],
                         ["Opens on the decision, then gives the reason", 'Writes "okay", never "OK"'])
        first = d["traits"][0]
        self.assertEqual(first["applies_to"], ["email", "im"])
        self.assertEqual(first["record"], {"for": 2, "against": 1})
        self.assertEqual([e["date"] for e in first["evidence"]], ["2026-11-02", "2026-11-09", "2026-11-20"])
        self.assertTrue(all({"kind", "what", "where"} <= set(e) for e in first["evidence"]))
        self.assertEqual(d["allowances"][0]["rule"], "heard:em-dash")
        self.assertEqual(d["rejected_directions"][0]["direction"], "jokier openings for launch posts")
        self.assertEqual(d["instructions"][0]["date"], "2026-11-02")

    def test_parser_problems_reach_the_page(self):
        s = self.serve("malformed.md")
        st, _, body = s.page_get("/__prose/profile")
        d = json.loads(body)
        self.assertEqual(st, 200)
        self.assertTrue(d["exists"])
        self.assertTrue(d["problems"])
        self.assertIn("line 10", d["problems"][0])

    def test_no_profile_yet(self):
        s = self.serve()
        st, _, body = s.page_get("/__prose/profile")
        self.assertEqual((st, json.loads(body)), (200, {"exists": False}))

    def test_refusals(self):
        s = self.serve("example.md")
        path = "/__prose/profile"
        self.assertEqual(request(s.port, "GET", path)[0], 401)
        self.assertEqual(request(s.port, "GET", path, headers={"X-Prose-Page": "wrong"})[0], 401)
        # the page token only works as a header here; the query form is for the feed
        self.assertEqual(request(s.port, "GET", path + "?k=" + s.page)[0], 401)
        self.assertEqual(request(s.port, "GET", path, headers={"X-Prose-Agent": s.agent})[0], 403)
        self.assertEqual(request(s.port, "GET", path, headers={"X-Prose-Page": s.agent})[0], 403)
        st, _, _ = request(s.port, "POST", path, {}, {"X-Prose-Page": s.page, "Origin": s.origin})
        self.assertEqual(st, 405)
        st, _, _ = request(s.port, "GET", path, headers={"X-Prose-Page": s.page,
                                                         "Host": f"evil.test:{s.port}"})
        self.assertEqual(st, 421)
        # a refused request gives no profile text away
        for headers in ({}, {"X-Prose-Agent": s.agent}):
            _, _, body = request(s.port, "GET", path, headers=headers)
            self.assertNotIn(b"okay", body)
            self.assertNotIn(b"Opens on the decision", body)


if __name__ == "__main__":
    unittest.main()
