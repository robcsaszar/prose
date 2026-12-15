"""Content-Security-Policy rewrites: the table in the spec, then end to end through the proxy."""

import re
import unittest

from onpage_helpers import Session, StubUpstream, answer, make_project, request

from onpage_server import rewrite_csp  # noqa: E402

ORIGIN = "http://localhost:41873"
F = "FRESH"


def rw(*policies):
    texts, nonce, counts = rewrite_csp(list(policies), ORIGIN, F)
    return texts, nonce, dict(counts)


class Table(unittest.TestCase):

    def test_no_policy(self):
        self.assertEqual(rw(), ([], F, {}))

    def test_script_self_is_unchanged(self):
        self.assertEqual(rw("script-src 'self'")[0], ["script-src 'self'"])

    def test_app_nonce_is_reused(self):
        texts, nonce, counts = rw("script-src 'nonce-abc'")
        self.assertEqual(texts, ["script-src 'nonce-abc'"])
        self.assertEqual(nonce, "abc")
        self.assertEqual(counts, {})

    def test_hash_only_gets_a_fresh_nonce(self):
        texts, nonce, counts = rw("script-src 'sha256-xyz='")
        self.assertEqual(texts, ["script-src 'sha256-xyz=' 'nonce-FRESH'"])
        self.assertEqual(nonce, F)
        self.assertEqual(counts, {"script-src": 1})

    def test_strict_dynamic_with_nonce_reuses(self):
        texts, nonce, _ = rw("script-src 'strict-dynamic' 'nonce-abc' https:")
        self.assertEqual(texts, ["script-src 'strict-dynamic' 'nonce-abc' https:"])
        self.assertEqual(nonce, "abc")

    def test_strict_dynamic_ignores_self(self):
        texts, nonce, _ = rw("script-src 'self' 'strict-dynamic' 'sha256-q='")
        self.assertEqual(texts, ["script-src 'self' 'strict-dynamic' 'sha256-q=' 'nonce-FRESH'"])

    def test_unsafe_inline_gets_self_not_a_nonce(self):
        texts, nonce, counts = rw("script-src 'unsafe-inline' https://cdn.example")
        self.assertEqual(texts, ["script-src 'unsafe-inline' https://cdn.example 'self'"])
        self.assertNotIn("nonce", texts[0])

    def test_none_is_replaced_by_the_nonce(self):
        texts, _, _ = rw("script-src 'none'")
        self.assertEqual(texts, ["script-src 'nonce-FRESH'"])

    def test_default_src_is_copied_not_widened(self):
        texts, _, counts = rw("default-src https://cdn.example")
        parts = [p.strip() for p in texts[0].split(";")]
        self.assertEqual(parts[0], "default-src https://cdn.example")
        self.assertIn("script-src https://cdn.example 'self'", parts)
        self.assertIn("style-src https://cdn.example 'nonce-FRESH'", parts)
        self.assertIn("connect-src https://cdn.example 'self'", parts)
        self.assertIn("frame-src https://cdn.example 'self'", parts)
        self.assertEqual(counts, {"script-src": 1, "style-src": 1, "connect-src": 1,
                                  "frame-src": 1})

    def test_connect_and_frame(self):
        texts, _, _ = rw("connect-src 'none'; frame-src https://player.example")
        self.assertEqual(texts, ["connect-src 'self'; frame-src https://player.example 'self'"])
        texts, _, _ = rw("connect-src https://api.example http://localhost:41873")
        self.assertEqual(texts, ["connect-src https://api.example http://localhost:41873"])
        texts, _, _ = rw("child-src blob:")
        self.assertEqual(texts, ["child-src blob: 'self'"])

    def test_style_cases(self):
        self.assertEqual(rw("style-src 'unsafe-inline'")[0], ["style-src 'unsafe-inline'"])
        texts, nonce, _ = rw("style-src 'self'")
        self.assertEqual(texts, ["style-src 'self' 'nonce-FRESH'"])
        texts, nonce, _ = rw("style-src 'nonce-n1'")
        self.assertEqual((texts, nonce), (["style-src 'nonce-n1'"], "n1"))
        texts, _, _ = rw("style-src 'unsafe-inline' 'sha256-a='")
        self.assertEqual(texts, ["style-src 'unsafe-inline' 'sha256-a=' 'nonce-FRESH'"])

    def test_one_nonce_for_both_needs(self):
        texts, nonce, _ = rw("script-src 'nonce-abc'; style-src 'nonce-abc'")
        self.assertEqual((nonce, texts), ("abc", ["script-src 'nonce-abc'; style-src 'nonce-abc'"]))
        texts, nonce, _ = rw("script-src 'nonce-abc'; style-src 'self'")
        self.assertEqual(nonce, F)
        self.assertEqual(texts, ["script-src 'nonce-abc' 'nonce-FRESH'; "
                                 "style-src 'self' 'nonce-FRESH'"])

    def test_two_policies_are_each_rewritten(self):
        texts, nonce, _ = rw("script-src 'sha256-a='", "default-src 'self'")
        self.assertEqual(texts[0], "script-src 'sha256-a=' 'nonce-FRESH'")
        self.assertIn("style-src 'self' 'nonce-FRESH'", texts[1])
        self.assertTrue(texts[1].startswith("default-src 'self'"))

    def test_case_and_unknown_directives_survive(self):
        texts, _, _ = rw("Script-Src 'SELF'; upgrade-insecure-requests; report-uri /r;")
        self.assertEqual(texts, ["Script-Src 'SELF'; upgrade-insecure-requests; report-uri /r;"])
        texts, _, _ = rw("SCRIPT-SRC 'SHA256-a='; foo-bar baz;")
        self.assertEqual(texts, ["SCRIPT-SRC 'SHA256-a=' 'nonce-FRESH'; foo-bar baz;"])

    def test_sandbox_and_trusted_types_left_alone(self):
        self.assertEqual(rw("sandbox; script-src 'none'")[0], ["sandbox; script-src 'none'"])
        texts, _, _ = rw("require-trusted-types-for 'script'; trusted-types app")
        self.assertEqual(texts, ["require-trusted-types-for 'script'; trusted-types app"])


class EndToEnd(unittest.TestCase):

    def setUp(self):
        self.up = StubUpstream()
        self.tmp, self.root = make_project()
        self.s = Session(self.root, upstream=self.up.url + "/")

    def tearDown(self):
        self.s.stop()
        self.up.close()
        self.tmp.cleanup()

    def test_headers_meta_and_counts(self):
        report = "script-src 'none'; report-uri /csp"
        body = (b"<html><head><meta http-equiv=\"Content-Security-Policy\" "
                b"content=\"script-src 'sha256-m='\"><title>t</title></head><body>"
                b"<meta http-equiv=\"Content-Security-Policy\" content=\"style-src 'none'\">"
                b"</body></html>")
        self.up.routes["/p"] = lambda h: answer(h, body=body, headers=[
            ("Content-Security-Policy", "script-src 'sha256-h='"),
            ("Content-Security-Policy", "default-src 'self'"),
            ("Content-Security-Policy-Report-Only", report)])
        st, h, out = request(self.s.port, "GET", "/p", headers={"Sec-Fetch-Dest": "document"})
        self.assertEqual(st, 200)
        nonce = re.search(rb'<script src="/__prose/onpage.js" defer nonce="([^"]+)"', out).group(1)
        nonce = nonce.decode()
        csp = h["content-security-policy"]
        self.assertEqual(csp[0], f"script-src 'sha256-h=' 'nonce-{nonce}'")
        self.assertIn(f"style-src 'self' 'nonce-{nonce}'", csp[1])
        self.assertEqual(h["content-security-policy-report-only"], [report])
        self.assertIn(f"content=\"script-src 'sha256-m=' 'nonce-{nonce}'\"".encode(), out)
        self.assertIn(b"content=\"style-src 'none'\"", out)
        counts = self.s.overview()["csp_rewrites"]
        self.assertEqual(counts, {"script-src": 2, "style-src": 1})


if __name__ == "__main__":
    unittest.main()
