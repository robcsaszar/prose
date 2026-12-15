"""Locate: from picked page text to file:line, with ranking, keys and honest not-found reasons."""

import shutil
import unittest

from onpage_helpers import ONPAGE_FIXTURES, make_project

import onpage_source as source  # noqa: E402

NEIGHBOURS = [{"rel": "after", "text": "Welcome back, Ana! Your notes stay private by default."},
              {"rel": "after", "text": "Start writing"},
              {"rel": "after", "text": "Our editor is built in order to keep you writing."},
              {"rel": "after", "text": "Read the terms"}]


def places(res):
    return [(c["file"], c["line"]) for c in res["candidates"]]


class Locate(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.tmp, cls.root = make_project({
            "src/utils/notify.ts": (ONPAGE_FIXTURES / "formats" / "src" / "notify.ts")
            .read_text(encoding="utf-8"),
            "dist/index.html": "<p>Built copy that must not be listed.</p>\n",
            "docs/pricing.md": "# Pricing\n\nPlans start small.\n",
            "docs/guide.md": "# Guide\n\nInstall the app. Open a folder. Start a note.\n",
        })
        shutil.copy(ONPAGE_FIXTURES / "formats" / "locales" / "en.yaml",
                    cls.root / "locales" / "app.en.yaml")
        shutil.copy(ONPAGE_FIXTURES / "formats" / "locales" / "fr.po", cls.root / "locales" / "fr.po")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def loc(self, text, **kw):
        return source.locate(str(self.root), text, **kw)

    def test_neighbours_single_out_the_component(self):
        res = self.loc("Create your account", neighbors=NEIGHBOURS, lang="en",
                       url="http://localhost:4000/signup")
        self.assertEqual(res["status"], "found")
        self.assertEqual(places(res)[0], ("src/components/SignupCard.tsx", 12))
        en = [c for c in res["candidates"] if c["file"] == "locales/en.json"]
        self.assertEqual(en[0]["key"], "signup.heading")
        self.assertTrue(any("neighbor" in e for e in res["candidates"][0]["evidence"]))

    def test_without_neighbours_it_is_ambiguous(self):
        res = self.loc("Create your account", lang="en")
        self.assertEqual(res["status"], "ambiguous")
        self.assertIn(("src/components/SignupCard.tsx", 12), places(res))
        self.assertIn(("locales/en.json", 12), places(res))
        self.assertNotIn("locales/de.po", [f for f, _ in places(res)])
        rel = source.related(str(self.root), "locales/en.json", 12, "Create your account",
                             "signup.heading", "en")
        po = [i for i in rel["items"] if i["file"] == "locales/de.po"]
        self.assertEqual(po[0]["kind"], "source-text")
        self.assertEqual(po[0]["line"], 8)
        self.assertIn("re-extracted", po[0]["warning"])

    def test_jsx_template_with_inline_element(self):
        res = self.loc("Welcome back, Ana! Your notes stay ⟦1⟧private⟦/1⟧ by default.")
        self.assertEqual(res["status"], "found")
        c = res["candidates"][0]
        self.assertEqual((c["file"], c["line"], c["match"]),
                         ("src/components/SignupCard.tsx", 14, "template"))

    def test_icu_other_branch(self):
        res = self.loc("Saved 3 notes")
        self.assertEqual(res["status"], "found")
        c = res["candidates"][0]
        self.assertEqual((c["file"], c["line"], c["match"], c["key"]),
                         ("locales/en.json", 6, "template", "app.saved"))

    def test_selection_matches_as_substring(self):
        res = self.loc("Install the app. Open a folder. Start a note.",
                       selection_text="Open a folder.")
        self.assertEqual(res["status"], "found")
        c = res["candidates"][0]
        self.assertEqual((c["file"], c["line"], c["match"]), ("docs/guide.md", 3, "substring"))

    def test_code_literal(self):
        res = self.loc("Draft deleted")
        self.assertEqual(res["status"], "found")
        c = res["candidates"][0]
        self.assertEqual((c["file"], c["line"], c["match"], c["kind"]),
                         ("src/utils/notify.ts", 2, "literal", "code"))

    def test_not_found_reasons(self):
        res = self.loc("$12.00 / month")
        self.assertEqual(res["status"], "not_found")
        self.assertIn("looks like data", res["reasons"])
        res = self.loc("Built copy that must not be listed.")
        self.assertEqual(res["status"], "not_found")
        self.assertTrue(any(r.startswith("only in generated files") and "dist/index.html" in r
                            for r in res["reasons"]), res["reasons"])
        res = self.loc("Entirely absent wording here")
        self.assertEqual(res["reasons"],
                         ["not in tracked source (may come from a CMS, an API or a package)"])
        res = self.loc("Saved. Your work is in the cloud now")
        self.assertEqual(res["status"], "not_found")

    def test_key_paths(self):
        en = self.root / "locales" / "en.json"
        self.assertEqual(source.key_at(str(en), "json", 12), "signup.heading")
        self.assertEqual(source.key_at(str(en), "json", 4), "app.tagline")
        yml = self.root / "locales" / "app.en.yaml"
        self.assertEqual(source.key_at(str(yml), "yaml", 4), "app.signup.heading")
        self.assertEqual(source.key_at(str(yml), "yaml", 7), "app.footer.note")
        po = self.root / "locales" / "fr.po"
        self.assertEqual(source.key_at(str(po), "po", 7), "menu|Open")
        self.assertEqual(source.key_at(str(po), "po", 11), "dialog|Open")
        res = self.loc("Create your account", lang="en")
        yaml_c = [c for c in res["candidates"] if c["file"] == "locales/app.en.yaml"]
        self.assertEqual(yaml_c[0]["key"], "app.signup.heading")

    def test_page_language_ranks_catalogues(self):
        res = self.loc("Start writing", lang="de")
        files = [f for f, _ in places(res)]
        self.assertLess(files.index("locales/de.po"), files.index("locales/en.json"))


if __name__ == "__main__":
    unittest.main()
