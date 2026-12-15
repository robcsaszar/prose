"""Proposals and apply: per-format edits, digests, stale files, refusals, BOM and CRLF."""

import json
import os
import shutil
import stat
import unittest

from onpage_helpers import ONPAGE_FIXTURES, Session, ask, make_project

import onpage_source as source  # noqa: E402


def propose(root, rel, line, old, new, **pick):
    p = {"text": old}
    p.update(pick)
    return source.build_proposal(str(root), rel, line, p, new, related_items=False)


def applied(root, prop):
    source.apply_proposal(str(root), prop)
    return (root / prop["file"]).read_text(encoding="utf-8")


class Formats(unittest.TestCase):

    def setUp(self):
        extra = {}
        for rel in ("locales/en.yaml", "locales/fr.po", "messages_de.properties",
                    "src/Terms.tsx", "src/notify.ts"):
            extra["x/" + rel] = (ONPAGE_FIXTURES / "formats" / rel).read_bytes()
        self.tmp, self.root = make_project(extra)

    def tearDown(self):
        self.tmp.cleanup()

    def test_json_escapes_quotes(self):
        prop = propose(self.root, "locales/en.json", 12, "Create your account",
                       'Make your "own" account')
        self.assertIn('-    "heading": "Create your account",', prop["diff"])
        self.assertIn('+    "heading": "Make your \\"own\\" account",', prop["diff"])
        self.assertEqual(prop["file"], "locales/en.json")
        self.assertIn('"heading": "Make your \\"own\\" account"', applied(self.root, prop))
        json.loads((self.root / "locales" / "en.json").read_text(encoding="utf-8"))

    def test_jsx_text_and_entities(self):
        prop = propose(self.root, "src/components/SignupCard.tsx", 12, "Create your account",
                       "Fish & chips > soup")
        text = applied(self.root, prop)
        # JSX text keeps a bare '&' that starts no entity; '<' and '>' are escaped
        self.assertIn("<h2>Fish & chips &gt; soup</h2>", text)
        with self.assertRaises(source.Refusal) as cm:
            propose(self.root, "src/components/SignupCard.tsx", 12, "Fish & chips > soup",
                    "Fish <em>now</em>")
        self.assertEqual(cm.exception.code, "fixed_strings")

    def test_jsx_template_keeps_expressions_and_tags(self):
        old = "Welcome back, Ana! Your notes stay ⟦1⟧private⟦/1⟧ by default."
        # a template match is written in the source's terms: {name}, not the rendered "Ana"
        new = "Hi again, {name}. Only you can read your ⟦1⟧notes⟦/1⟧."
        prop = propose(self.root, "src/components/SignupCard.tsx", 14, old, new)
        text = applied(self.root, prop)
        self.assertIn("Hi again, {name}. Only you can read your <strong>notes</strong>.", text)
        with self.assertRaises(source.Refusal) as cm:
            propose(self.root, "src/components/SignupCard.tsx", 14,
                    "Hi again, Ana. Only you can read your ⟦1⟧notes⟦/1⟧.",
                    "Hi again. Your ⟦1⟧notes⟦/1⟧ are private.")
        self.assertEqual(cm.exception.code, "fixed_strings")

    def test_inline_link_needs_tokens(self):
        rel = "x/src/Terms.tsx"
        old = "Agree to the ⟦1⟧terms⟦/1⟧ first"
        prop = propose(self.root, rel, 4, old, "Read the ⟦1⟧rules⟦/1⟧ before you start")
        text = applied(self.root, prop)
        self.assertIn('Read the <a href="/terms" className="link">rules</a> before you start',
                      text)
        with self.assertRaises(source.Refusal) as cm:
            propose(self.root, rel, 4, "Read the ⟦1⟧rules⟦/1⟧ before you start",
                    "Read the rules before you start")
        self.assertEqual(cm.exception.code, "structure_mismatch")

    def test_yaml_po_properties_and_code(self):
        prop = propose(self.root, "x/locales/en.yaml", 7, "It's free", "It's free, always")
        self.assertIn("note: 'It''s free, always'", applied(self.root, prop))
        prop = propose(self.root, "x/locales/fr.po", 11, "Ouvrir le fichier",
                       'Ouvrir "le" fichier')
        self.assertIn('msgstr "Ouvrir \\"le\\" fichier"', applied(self.root, prop))
        prop = propose(self.root, "x/messages_de.properties", 1, "Grüße aus Berlin",
                       "Viele Grüße")
        self.assertIn("greeting=Viele Gr\\u00fc\\u00dfe", applied(self.root, prop))
        prop = propose(self.root, "x/src/notify.ts", 2, "Draft deleted", 'Draft "gone"')
        self.assertIn('toast("Draft \\"gone\\"");', applied(self.root, prop))

    def test_markdown_selection(self):
        rel = "docs/getting-started.md"
        lines = (self.root / rel).read_text(encoding="utf-8").splitlines()
        n, line = next((i, l) for i, l in enumerate(lines, 1) if len(l.split()) > 5
                       and not l.startswith("#"))
        word = line.split()[2].strip(".,")
        start = line.index(word)
        pick = {"text": line, "selection": {"start": start, "end": start + len(word),
                                           "text": word}}
        prop = source.build_proposal(str(self.root), rel, n, pick, "QQQ",
                                     related_items=False)
        self.assertEqual(prop["expect"]["text"], line[:start] + "QQQ" + line[start + len(word):])
        self.assertIn("+" + line[:start] + "QQQ", prop["diff"])

    def test_refused_targets(self):
        (self.root / "AGENTS.md").write_text("Do this.\n", encoding="utf-8")
        cases = [("../outside.txt", "outside_project"), ("AGENTS.md", "instruction_file"),
                 ("dist/index.html", "generated")]
        for rel, code in cases:
            with self.assertRaises(source.Refusal) as cm:
                propose(self.root, rel, 1, "Do this.", "Do that.")
            self.assertEqual(cm.exception.code, code, rel)
        (self.root / "latin.txt").write_bytes(b"caf\xe9 au lait\n")
        with self.assertRaises(source.Refusal) as cm:
            propose(self.root, "latin.txt", 1, "café au lait", "tea")
        self.assertEqual(cm.exception.code, "not_utf8")
        with self.assertRaises(source.Refusal) as cm:
            propose(self.root, "locales/en.json", 13, "Create your account", "Make one")
        self.assertEqual(cm.exception.code, "not_at_location")

    def test_bom_crlf_and_mode_are_kept(self):
        rel = "locales/crlf.json"
        body = '{\r\n  "a": "Hello there",\r\n  "b": "Bye"\r\n}\r\n'
        path = self.root / rel
        path.write_bytes(b"\xef\xbb\xbf" + body.encode("utf-8"))
        os.chmod(path, 0o640)
        prop = propose(self.root, rel, 2, "Hello there", "Hi")
        self.assertNotIn("\r", prop["diff"].replace("\r\n", "\n").replace("\n", ""))
        source.apply_proposal(str(self.root), prop)
        data = path.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(data[3:].decode("utf-8"), body.replace("Hello there", "Hi"))
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)

    def test_stale_and_digest(self):
        prop = propose(self.root, "locales/en.json", 13, "Start writing", "Begin")
        again = propose(self.root, "locales/en.json", 13, "Start writing", "Begin")
        self.assertEqual(prop["digest"], again["digest"])
        other = propose(self.root, "locales/en.json", 13, "Start writing", "Go")
        self.assertNotEqual(prop["digest"], other["digest"])
        path = self.root / "locales" / "en.json"
        path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        with self.assertRaises(source.Refusal) as cm:
            source.apply_proposal(str(self.root), prop)
        self.assertEqual(cm.exception.code, "stale")
        self.assertIn('"Start writing"', path.read_text(encoding="utf-8"))

    def test_patch_bounds(self):
        rel = "src/components/SignupCard.tsx"
        lines = (self.root / rel).read_text(encoding="utf-8").splitlines()
        good = ("--- a/src/components/SignupCard.tsx\n+++ b/src/components/SignupCard.tsx\n"
                f"@@ -12,1 +12,1 @@\n-{lines[11]}\n+{lines[11].replace('Create', 'Open')}\n")
        prop = source.build_proposal(str(self.root), rel, 12, {"text": "Create your account"},
                                     "Open your account", patch_text=good, related_items=False)
        self.assertEqual(prop["match"], "patch")
        bad = good.replace("src/components/SignupCard.tsx", "README.md")
        with self.assertRaises(source.Refusal) as cm:
            source.build_proposal(str(self.root), rel, 12, {"text": "Create your account"},
                                  "x", patch_text=bad, related_items=False)
        self.assertEqual(cm.exception.code, "patch_out_of_bounds")


class ApplyFlow(unittest.TestCase):
    """propose, approve, apply and revert through the CLI against an in-process server."""

    def setUp(self):
        self.tmp, self.root = make_project()
        self.s = Session(self.root)

    def tearDown(self):
        self.s.stop()
        self.tmp.cleanup()

    def test_flow(self):
        s = self.s
        st, data = ask(s, count=3)
        self.assertEqual(st, 200)
        s.take(after=0, wait=0.2)
        code, out, err = s.cli("propose", "--pick", "p1", "--text", "Make an account")
        self.assertEqual(code, 1)
        self.assertEqual(err["error"], "ambiguous")
        code, out, err = s.cli("propose", "--pick", "p1", "--text", "Make an account",
                               "--at", "src/components/SignupCard.tsx:12")
        self.assertEqual(code, 0, err)
        xid, digest = out["proposal"], out["digest"]
        self.assertTrue(any(r["file"] == "locales/de.po" and r["id"].startswith(xid + ".r")
                            for r in out["related"]))
        code, _, err = s.cli("apply", "--proposal", xid)
        self.assertEqual((code, err["error"]), (1, "no_approval"))
        st, _ = s.event({"type": "approve", "proposal": xid, "digest": digest})
        self.assertEqual(st, 200)
        code, out, err = s.cli("apply", "--proposal", xid)
        self.assertEqual(code, 0, err)
        self.assertEqual(out["expect"]["text"], "Make an account")
        src = (self.root / "src/components/SignupCard.tsx").read_text(encoding="utf-8")
        self.assertIn("Make an account", src)
        self.assertEqual(s.overview()["proposals"][xid]["phase"], "applied")
        code, _, err = s.cli("apply", "--proposal", xid)
        self.assertEqual((code, err["error"]), (1, "phase"))
        code, out, err = s.cli("propose", "--pick", "p1", "--revert", xid)
        self.assertEqual(code, 0, err)
        st, _ = s.event({"type": "approve", "proposal": out["proposal"], "digest": out["digest"]})
        code, _, err = s.cli("apply", "--proposal", out["proposal"])
        self.assertEqual(code, 0, err)
        src = (self.root / "src/components/SignupCard.tsx").read_text(encoding="utf-8")
        self.assertIn("Create your account", src)

    def test_fit_failure_of_the_chosen_row_is_a_warning(self):
        # the overlay sends measurements per row, keyed "0".."N"; the warning compares
        # the chosen row with row 0 at the same width
        s = self.s
        ask(s, text="Start writing", count=3)
        s.take(after=0, wait=0.2)
        rows = [{"n": n, "name": f"Dir {n}", "text": t, "changed": "", "flags_kept": [],
                 "scan": []} for n, t in ((1, "Begin"), (2, "Begin writing your first note"),
                                          (3, "Write"))]
        st, data = s.agent_post({"type": "bench", "pick": "p1", "medium": "docs", "mode": "full",
                                 "rows": rows})
        self.assertEqual(st, 200, data)

        def m(lines, over=0, cut=False, shown=True, width=375):
            return {"shown": shown, "width": width, "lines": lines, "overflow_px": over,
                    "truncated": cut, "overlap": False, "label_in_name": None}
        fit = {"0": {"now": m(1, width=1280), "narrow": m(1)},
               "1": {"now": m(1, width=1280), "narrow": {"shown": False, "width": 375}},
               "2": {"now": m(1, width=1280), "narrow": m(2, over=14, cut=True)},
               "3": {"now": m(1, width=1280), "narrow": None}}
        st, data = s.event({"type": "outcome", "pick": "p1", "choice": "variant", "variant": 2,
                            "fit": fit})
        self.assertEqual(st, 200, data)
        code, out, err = s.cli("propose", "--pick", "p1", "--variant", "2",
                               "--at", "locales/en.json:13")
        self.assertEqual(code, 0, err)
        self.assertIn("the chosen row failed a fit check: narrow: 1 → 2 lines; "
                      "narrow: overflows 14 px; narrow: cut off", out["warnings"])
        import onpage
        self.assertIsNone(onpage.fit_failure({"fit": fit}, 1))
        self.assertIsNone(onpage.fit_failure({"fit": fit}, 3))
        self.assertIsNone(onpage.fit_failure({"fit": None}, 2))

    def test_stale_after_approve(self):
        s = self.s
        ask(s, text="Start writing", count=3)
        code, out, err = s.cli("propose", "--pick", "p1", "--text", "Begin",
                               "--at", "locales/en.json:13")
        self.assertEqual(code, 0, err)
        s.event({"type": "approve", "proposal": out["proposal"], "digest": out["digest"]})
        path = self.root / "locales" / "en.json"
        path.write_text(path.read_text(encoding="utf-8").replace("Saved", "Kept"),
                        encoding="utf-8")
        code, _, err = s.cli("apply", "--proposal", out["proposal"])
        self.assertEqual((code, err["error"]), (1, "stale"))
        self.assertEqual(s.overview()["proposals"][out["proposal"]]["phase"], "stale")


if __name__ == "__main__":
    unittest.main()
