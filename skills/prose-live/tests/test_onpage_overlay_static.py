"""A static safety check of the overlay script; no JavaScript runtime is assumed."""

import re
import shutil
import subprocess
import unittest

from helpers import HERE

ASSETS = HERE.parent / "assets"
JS = ASSETS / "onpage.js"
CSS = ASSETS / "onpage.css"
BUDGET = 200 * 1024


def strip_comments(src):
    """The script with // and /* */ comments blanked (strings kept), so prose in comments
    does not trip the checks."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c in "\"'`":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            out.append(src[i:j + 1])
            i = j + 1
        elif src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


@unittest.skipUnless(JS.exists(), "assets/onpage.js is not built yet")
class OverlaySource(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.raw = JS.read_bytes()
        cls.src = strip_comments(cls.raw.decode("utf-8"))

    def test_encoding_and_size(self):
        self.raw.decode("utf-8")
        self.assertLess(len(self.raw), BUDGET)

    def test_no_html_sinks_or_eval(self):
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(",
                    "new Function", 'setTimeout("', "setTimeout('", 'setInterval("',
                    "setInterval('", "javascript:", "setAttribute('style'",
                    'setAttribute("style"'):
            self.assertNotIn(bad, self.src, bad)

    def test_no_remote_urls_or_modules(self):
        self.assertIsNone(re.search(r"https?://", self.src))
        self.assertIsNone(re.search(r"(?m)^\s*import\s", self.src))
        self.assertIsNone(re.search(r"\bimport\s*\(", self.src))

    def test_css_text_only_on_overlay_nodes(self):
        for m in re.finditer(r"([\w$.\]\)]+)\.style\.cssText\s*=", self.src):
            receiver = m.group(1).split(".")[-1].lower()
            self.assertTrue(any(k in receiver for k in ("host", "dock", "layer", "box", "frame",
                                                        "overlay", "pill", "outline", "panel",
                                                        "mark", "el", "node", "badge")),
                            m.group(0))

    def test_message_listeners_check_origin(self):
        # postMessage arrives on the window; an EventSource 'message' listener is not one
        listeners = [m.start() for m in re.finditer(
            r"(?:\b(?:window|self|globalThis|top|parent)\.|(?<![\w.$]))"
            r"(?:addEventListener\(\s*['\"]message['\"]|onmessage\s*=)", self.src)]
        self.assertTrue(listeners or "postMessage" not in self.src,
                        "the script uses postMessage but no window message listener was found")
        for at in listeners:
            body = self.src[at:at + 1500]
            self.assertRegex(body, r"\.origin\b", "a message listener must check event.origin")

    def test_every_related_kind_has_a_label(self):
        # the kinds onpage_source.related() emits must be the keys the dock labels
        py = (HERE.parent / "scripts" / "onpage_source.py").read_text(encoding="utf-8")
        body = py[py.index("def related("):py.index("# --- Bench checks")]
        kinds = set(re.findall(r'add\("([a-z-]+)"', body))
        self.assertGreaterEqual(len(kinds), 6)
        table = re.search(r"RELATED_LABEL\s*=\s*\{(.*?)\};", self.src, re.S).group(1)
        labels = set(re.findall(r"(?:'([a-z-]+)'|\b([a-z]+))\s*:", table))
        labels = {a or b for a, b in labels}
        self.assertEqual(kinds - labels, set())

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_node_syntax_check(self):
        proc = subprocess.run(["node", "--check", str(JS)], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    @unittest.skipUnless(CSS.exists(), "assets/onpage.css is not built yet")
    def test_css_has_required_variants(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertIn(":host", css)
        self.assertIn("prefers-color-scheme: dark", css.replace("  ", " "))
        self.assertIn("forced-colors", css)
        self.assertIsNone(re.search(r"https?://", css))


if __name__ == "__main__":
    unittest.main()
