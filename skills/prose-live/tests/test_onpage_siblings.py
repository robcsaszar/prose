"""Sibling inline elements: a button or link in a row of siblings locates and edits on its own."""

import unittest

from onpage_helpers import make_project

import onpage_source as source  # noqa: E402

PAGE = """<!DOCTYPE html>
<html lang="en">
<body>
<header>
  <ul class="menu">
    <li><a href="/features">Features</a></li>
    <li><a href="/pricing">Plans and pricing</a></li>
  </ul>
</header>
<main>
  <h1>Notes that turn into plans</h1>
  <div class="actions">
    <a class="btn primary" href="#signup">Start writing free</a>
    <a class="btn ghost" href="#demo">Watch a two-minute demo</a>
  </div>
</main>
<footer>
  <nav><a href="#privacy">Privacy</a><a href="#terms">Terms of use</a><a href="#status">Status</a></nav>
</footer>
</body>
</html>
"""

JSX = """export function Links() {
  return (
    <p className="links">
      <a href="/docs">Read the docs</a>
      <a href="/blog">Visit the blog</a>
    </p>
  );
}
"""


class Siblings(unittest.TestCase):

    def setUp(self):
        self.tmp, self.root = make_project({"site/landing.html": PAGE,
                                            "src/components/Links.tsx": JSX})

    def tearDown(self):
        self.tmp.cleanup()

    def found(self, text, rel, line):
        res = source.locate(str(self.root), text, lang="en")
        self.assertEqual(res["status"], "found", (text, res))
        c = res["candidates"][0]
        self.assertEqual((c["file"], c["line"], c["match"]), (rel, line, "exact"), (text, c))

    def write(self, rel, line, old, new):
        before = (self.root / rel).read_text(encoding="utf-8")
        prop = source.build_proposal(str(self.root), rel, line, {"text": old}, new,
                                     related_items=False)
        source.apply_proposal(str(self.root), prop)
        after = (self.root / rel).read_text(encoding="utf-8")
        self.assertEqual(after, before.replace(">" + old + "<", ">" + new + "<", 1))
        return prop

    def test_button_pair_in_one_div(self):
        self.found("Start writing free", "site/landing.html", 13)
        self.found("Watch a two-minute demo", "site/landing.html", 14)
        prop = self.write("site/landing.html", 13, "Start writing free", "Start free")
        self.assertEqual(prop["match"], "element")
        self.write("site/landing.html", 14, "Watch a two-minute demo", "See it in two minutes")

    def test_footer_links_without_whitespace(self):
        self.found("Terms of use", "site/landing.html", 18)
        self.found("Status", "site/landing.html", 18)
        self.write("site/landing.html", 18, "Terms of use", "Terms")
        text = (self.root / "site/landing.html").read_text(encoding="utf-8")
        self.assertIn('<a href="#privacy">Privacy</a><a href="#terms">Terms</a>'
                      '<a href="#status">Status</a>', text)

    def test_nav_list(self):
        self.found("Plans and pricing", "site/landing.html", 7)
        self.write("site/landing.html", 7, "Plans and pricing", "Pricing")

    def test_jsx_sibling_links(self):
        self.found("Visit the blog", "src/components/Links.tsx", 5)
        self.found("Read the docs", "src/components/Links.tsx", 4)
        self.write("src/components/Links.tsx", 5, "Visit the blog", "Read the blog")
        text = (self.root / "src/components/Links.tsx").read_text(encoding="utf-8")
        self.assertIn('<a href="/docs">Read the docs</a>\n      <a href="/blog">Read the blog</a>',
                      text)

    def test_a_partial_match_is_not_an_element(self):
        # "Start writing" is part of an element's text, not a whole element
        res = source.locate(str(self.root), "Start writing", lang="en")
        self.assertNotIn(("site/landing.html", 13),
                         [(c["file"], c["line"]) for c in res["candidates"]
                          if c["match"] == "exact"])
        with self.assertRaises(source.Refusal):
            source.build_proposal(str(self.root), "site/landing.html", 13,
                                  {"text": "Start writing ⟦1⟧free⟦/1⟧"}, "Begin ⟦1⟧free⟦/1⟧",
                                  related_items=False)


if __name__ == "__main__":
    unittest.main()
