"""voice.py: profile round trips, Record counts, byte stability, refusals, measure."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from helpers import (HAS_GIT, SAMPLES, SCANNER, VOICE, VOICE_PY, git, in_git_tree, run)

import voice

TRAIT = "Opens on the decision, then gives the reason"

# The calls that rebuild the example in prose's references/voice-profile.md.
EXAMPLE_CALLS = [
    ["add-evidence", "--trait", TRAIT, "--kind", "sample", "--applies-to", "email, im",
     "--what", "all three status emails open with the decision", "--where", "q3-update.md:1",
     "--date", "2026-11-02"],
    ["add-evidence", "--trait", TRAIT, "--kind", "correction", "--against",
     "--what", "moved the reason above the decision in a reply to a new client",
     "--where", "reply.md:3", "--date", "2026-11-20"],
    # Recorded after the correction but dated before it: it goes between.
    ["add-evidence", "--trait", TRAIT, "--kind", "pick",
     "--what", "chose the variant that led with \"We're shipping Friday\"",
     "--where", "release-mail.md:1", "--date", "2026-11-09"],
    ["add-evidence", "--trait", 'Writes "okay", never "OK"', "--kind", "sample",
     "--what", '"okay" six times across four samples, "OK" never', "--where", "pasted",
     "--date", "2026-11-02"],
    ["allow", "--rule", "heard:em-dash",
     "--evidence", "spaced dashes in 9 of 11 blog paragraphs (essay-1.md:4)"],
    ["reject-direction", "--direction", "jokier openings for launch posts",
     "--where", "launch-post.md:1", "--date", "2026-11-09"],
    ["instruct", "--text", "Never call our customers users.", "--date", "2026-11-02"],
    ["samples", "--text", "4 pieces, about 3,200 words (3 blog posts, 1 email), "
     "author-written without AI help.", "--date", "2026-11-02"],
]


class Profile(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="prose-live-voice-")
        self.dir = Path(self.tmp.name)
        self.path = self.dir / ".prose" / "voice.md"

    def tearDown(self):
        self.tmp.cleanup()

    def v(self, *args, path=None):
        cmd, rest = args[0], args[1:]
        return run(VOICE_PY, cmd, "--file", path or self.path, *rest, cwd=self.dir)

    def copy_fixture(self, name):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(VOICE / name, self.path)
        return self.path.read_bytes()

    def build_example(self, path=None):
        for call in EXAMPLE_CALLS:
            out, err, code = self.v(*call, path=path)
            self.assertEqual(code, 0, err)

    # --- round trips --------------------------------------------------------

    def test_rebuilds_the_reference_example_exactly(self):
        self.build_example()
        self.assertEqual(self.path.read_text(encoding="utf-8"),
                         (VOICE / "example.md").read_text(encoding="utf-8"))

    def test_scanner_accepts_the_written_profile(self):
        self.build_example()
        proc = subprocess.run([sys.executable, str(SCANNER), "--profile", str(self.path)],
                              input="A pause — then the point.\n", capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_show_json(self):
        self.build_example()
        out, err, code = self.v("show", "--json")
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        self.assertEqual(data["calibrated"], "2026-11-02")
        self.assertEqual([t["rule"] for t in data["traits"]], [TRAIT, 'Writes "okay", never "OK"'])
        first = data["traits"][0]
        self.assertEqual(first["applies_to"], ["email", "im"])
        self.assertEqual(first["record"], {"for": 2, "against": 1})
        self.assertEqual([e["kind"] for e in first["evidence"]], ["sample", "pick", "correction"])
        self.assertEqual(data["allowances"][0]["rule"], "heard:em-dash")
        self.assertEqual(data["rejected_directions"][0]["direction"],
                         "jokier openings for launch posts")
        self.assertEqual(data["instructions"][0]["text"], '"Never call our customers users."')
        self.assertEqual(data["problems"], [])

    def test_show_text_and_missing_profile(self):
        out, err, code = self.v("show")
        self.assertEqual(code, 1)
        self.assertIn("no profile at", out)
        self.build_example()
        out, err, code = self.v("show")
        self.assertEqual(code, 0, err)
        self.assertIn("record: 2 for, 1 against", out)
        self.assertIn("problems: none", out)

    def test_first_write_creates_folder_and_preamble(self):
        out, err, code = self.v("instruct", "--text", "Say okay.", "--date", "2026-01-05")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.path.read_text(encoding="utf-8"),
                         "# Voice profile\n\nSamples: none yet\nCalibrated: none yet\n\n"
                         "## Instructions\n- \"Say okay.\" (2026-01-05)\n")

    def test_new_trait_goes_before_the_special_sections(self):
        self.build_example()
        out, err, code = self.v("add-evidence", "--trait", "Short paragraphs in email",
                                "--kind", "pick", "--what", "chose the two-line version",
                                "--where", "mail.md:2", "--applies-to", "email",
                                "--date", "2026-12-01")
        self.assertEqual(code, 0, err)
        text = self.path.read_text(encoding="utf-8")
        self.assertLess(text.index("## Short paragraphs in email"),
                        text.index("## Scanner allowances"))
        self.assertIn("## Short paragraphs in email\nApplies to: email\nRecord: 1 for, 0 against\n"
                      "- 2026-12-01 pick: chose the two-line version (mail.md:2)\n\n"
                      "## Scanner allowances", text)

    def test_record_recount(self):
        calls = (("pick", False), ("reject", False), ("correction", True),
                 ("blend", False), ("correction", True))
        for n, (kind, against) in enumerate(calls):
            args = ["add-evidence", "--trait", "Uses okay", "--kind", kind,
                    "--what", f"{kind} line {n}", "--where", "a.md:1", "--date", "2026-02-01"]
            if against:
                args.append("--against")
            out, err, code = self.v(*args)
            self.assertEqual(code, 0, err)
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("Record: 3 for, 2 against", text)
        self.assertEqual(text.count("- 2026-02-01 "), 5)

    def test_oldest_first(self):
        for date in ("2026-03-10", "2026-01-02", "2026-03-01", "2026-04-01"):
            out, err, code = self.v("add-evidence", "--trait", "Uses okay", "--kind", "pick",
                                    "--what", f"pick on {date}", "--where", "a.md:1",
                                    "--date", date)
            self.assertEqual(code, 0, err)
        dates = [l[2:12] for l in self.path.read_text(encoding="utf-8").splitlines()
                 if l.startswith("- 2026")]
        self.assertEqual(dates, ["2026-01-02", "2026-03-01", "2026-03-10", "2026-04-01"])

    def test_applies_to_update(self):
        self.build_example()
        out, err, code = self.v("add-evidence", "--trait", TRAIT, "--kind", "pick",
                                "--what", "led with the decision in a docs note",
                                "--where", "notes.md:1", "--applies-to", "docs,email,im",
                                "--date", "2026-12-01")
        self.assertEqual(code, 0, err)
        self.assertIn("Applies to changes from 'email, im' to 'email, im, docs'", err)
        self.assertIn("Applies to: email, im, docs\nRecord: 3 for, 1 against",
                      self.path.read_text(encoding="utf-8"))

    def test_allow_adds_then_extends(self):
        out, err, code = self.v("allow", "--rule", "empty:wordy", "--evidence", "first (a.md:1)")
        self.assertEqual(code, 0, err)
        out, err, code = self.v("allow", "--rule", "empty:wordy", "--evidence", "second (b.md:2)")
        self.assertEqual(code, 0, err)
        self.assertIn("## Scanner allowances\n- empty:wordy: first (a.md:1); second (b.md:2)\n",
                      self.path.read_text(encoding="utf-8"))

    def test_allow_validates_the_rule_id(self):
        out, err, code = self.v("allow", "--rule", "heard:no-such-rule", "--evidence", "x")
        self.assertEqual(code, 2)
        self.assertIn("unknown rule id", err)
        out, err, code = self.v("allow", "--rule", "em-dash", "--evidence", "x")
        self.assertEqual(code, 2)
        self.assertIn("category:rule", err)
        out, err, code = self.v("allow", "--rule", "sold:em-dash", "--evidence", "x")
        self.assertEqual(code, 2)
        self.assertFalse(self.path.exists())

    def test_instruct_keeps_words_verbatim(self):
        out, err, code = self.v("instruct", "--text", '"Don\'t say \'leverage\'."',
                                "--date", "2026-01-01")
        self.assertEqual(code, 0, err)
        self.assertTrue(self.path.read_text(encoding="utf-8").endswith(
            "- \"Don't say 'leverage'.\" (2026-01-01)\n"))

    def test_samples_replaces_preamble_lines(self):
        self.build_example()
        out, err, code = self.v("samples", "--text", "Samples: 5 pieces, about 4,000 words",
                                "--date", "2026-12-01")
        self.assertEqual(code, 0, err)
        lines = self.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[:4], ["# Voice profile", "", "Samples: 5 pieces, about 4,000 words",
                                     "Calibrated: 2026-12-01"])

    def test_hand_edits_survive(self):
        before = self.copy_fixture("hand-edited.md").decode("utf-8")
        out, err, code = self.v("add-evidence", "--trait", "Sets off asides with paired dashes",
                                "--kind", "correction", "--what", "put the brackets back as dashes",
                                "--where", "drafts/retro.md:9", "--date", "2026-05-02")
        self.assertEqual(code, 0, err)
        after = self.path.read_text(encoding="utf-8")
        self.assertIn("The writer brackets a short aside", after)
        self.assertIn("Record: 3 for, 0 against", after)
        old = [l for l in before.splitlines() if not l.startswith("Record:")]
        new = after.splitlines()
        self.assertEqual([l for l in new if l in old], old)

    # --- byte stability -----------------------------------------------------

    def test_byte_stable(self):
        other = self.dir / "other" / "voice.md"
        self.build_example()
        self.build_example(path=other)
        first = self.path.read_bytes()
        self.assertEqual(first, other.read_bytes())
        # Recording the same lines again changes nothing.
        for call in EXAMPLE_CALLS:
            out, err, code = self.v(*call)
            self.assertEqual(code, 0, err)
        self.assertEqual(self.path.read_bytes(), first)

    def test_dry_run_writes_nothing(self):
        out, err, code = self.v("add-evidence", "--trait", "Uses okay", "--kind", "pick",
                                "--what", "x", "--where", "a.md:1", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("+Record: 1 for, 0 against", out)
        self.assertFalse(self.path.exists())

    def test_crlf_is_kept(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes((VOICE / "hand-edited.md").read_bytes().replace(b"\n", b"\r\n"))
        out, err, code = self.v("instruct", "--text", "Short.", "--date", "2026-06-01")
        self.assertEqual(code, 0, err)
        data = self.path.read_bytes()
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))

    # --- refusals -----------------------------------------------------------

    def test_refuses_a_record_that_does_not_match(self):
        before = self.copy_fixture("mismatch.md")
        out, err, code = self.v("add-evidence", "--trait", "Ends emails with the next step",
                                "--kind", "pick", "--what", "x", "--where", "a.md:1")
        self.assertEqual(code, 1)
        self.assertIn("Record says 3 for, 0 against, but the section has 1 evidence lines", err)
        self.assertEqual(self.path.read_bytes(), before)

    def test_refuses_a_malformed_evidence_line(self):
        before = self.copy_fixture("malformed.md")
        out, err, code = self.v("add-evidence", "--trait", "Ends emails with the next step",
                                "--kind", "pick", "--what", "x", "--where", "a.md:1")
        self.assertEqual(code, 1)
        self.assertIn("not an evidence line", err)
        self.assertIn("- liked the short one", err)
        self.assertNotIn("{l.strip()}", err)
        self.assertEqual(self.path.read_bytes(), before)

    def test_refuses_duplicate_sections(self):
        text = (VOICE / "hand-edited.md").read_text(encoding="utf-8")
        self.path.parent.mkdir(parents=True)
        self.path.write_text(text + "\n## Instructions\n- \"Again.\" (2026-03-03)\n",
                             encoding="utf-8")
        before = self.path.read_bytes()
        out, err, code = self.v("instruct", "--text", "More.", "--date", "2026-06-01")
        self.assertEqual(code, 1)
        self.assertIn("appears twice", err)
        self.assertEqual(self.path.read_bytes(), before)

    def test_guard_refuses_to_drop_or_reorder_evidence(self):
        old = (VOICE / "example.md").read_text(encoding="utf-8").splitlines()
        evidence = next(i for i, l in enumerate(old) if l.startswith("- 2026-11-09 pick"))
        dropped = old[:evidence] + old[evidence + 1:]
        with self.assertRaises(voice.Refused):
            voice.check_preserved(old, dropped)
        edited = list(old)
        edited[evidence] = edited[evidence].replace("Friday", "Monday")
        with self.assertRaises(voice.Refused):
            voice.check_preserved(old, edited)
        swapped = list(old)
        swapped[evidence], swapped[evidence + 1] = swapped[evidence + 1], swapped[evidence]
        with self.assertRaises(voice.Refused):
            voice.check_preserved(old, swapped)
        allowance = next(i for i, l in enumerate(old) if l.startswith("- heard:em-dash"))
        shortened = list(old)
        shortened[allowance] = "- heard:em-dash: spaced"
        with self.assertRaises(voice.Refused):
            voice.check_preserved(old, shortened)
        recounted = [l.replace("Record: 2 for", "Record: 3 for") for l in old]
        voice.check_preserved(old, recounted + ["- 2026-12-01 pick: new (a.md:1)"])

    def test_no_command_deletes(self):
        out, err, code = run(VOICE_PY, "remove", "--trait", TRAIT)
        self.assertEqual(code, 2)
        self.assertIn("invalid choice", err)

    # --- usage errors -------------------------------------------------------

    def test_usage_errors(self):
        base = ["add-evidence", "--trait", "T", "--kind", "pick", "--what", "w"]
        cases = [
            (base + ["--where", "nowhere"], "--where must be file:line or 'pasted'"),
            (base + ["--where", "a.md:1", "--date", "2026-13-01"], "--date must be YYYY-MM-DD"),
            (base + ["--where", "a.md:1", "--applies-to", "slides"], "unknown medium"),
            (base + ["--where", "a.md:1", "--applies-to", "all,blog"], "cannot be combined"),
            (["add-evidence", "--trait", "Instructions", "--kind", "pick", "--what", "w",
              "--where", "a.md:1"], "reserved section"),
            (["add-evidence", "--trait", "T", "--kind", "liked", "--what", "w",
              "--where", "a.md:1"], "invalid choice"),
            (["add-evidence", "--trait", "T", "--kind", "pick", "--what", "two\nlines",
              "--where", "a.md:1"], "single line"),
        ]
        for args, message in cases:
            with self.subTest(args=args):
                out, err, code = self.v(*args)
                self.assertEqual(code, 2)
                self.assertIn(message, err)
        self.assertFalse(self.path.exists())

    # --- location -----------------------------------------------------------

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_default_location_is_the_git_root(self):
        git(self.dir, "init", "-q")
        sub = self.dir / "src" / "deep"
        sub.mkdir(parents=True)
        out, err, code = run(VOICE_PY, "instruct", "--text", "Hi.", "--date", "2026-01-01",
                             cwd=sub)
        self.assertEqual(code, 0, err)
        self.assertTrue((self.dir / ".prose" / "voice.md").exists())
        self.assertFalse((sub / ".prose").exists())

    def test_default_location_outside_git_is_cwd(self):
        if in_git_tree(self.dir):
            self.skipTest("temp folder is inside a git work tree")
        out, err, code = run(VOICE_PY, "instruct", "--text", "Hi.", "--date", "2026-01-01",
                             cwd=self.dir)
        self.assertEqual(code, 0, err)
        self.assertTrue((self.dir / ".prose" / "voice.md").exists())


class Measure(unittest.TestCase):

    def measure(self, *files, stdin=""):
        out, err, code = run(VOICE_PY, "measure", *files, "--json", cwd=SAMPLES, stdin=stdin)
        self.assertEqual(code, 0, err)
        data = json.loads(out)
        return data, {c["id"]: c for c in data["candidates"]}

    def test_fixture_samples(self):
        data, c = self.measure("essay.md", "update.txt")
        self.assertEqual(data["words"], 163)
        expected = {
            "headings": ("Headings in sentence case",
                         "headings in sentence case: 4 of 4 (title case 0, lowercase 0, "
                         "all caps 0, unclassified 0)", "essay.md:1"),
            "dashes": ("Uses spaced em dashes", None, "essay.md:5"),
            "apostrophes": ("Uses straight apostrophes", "8 of 8 apostrophes are straight",
                            "essay.md:5"),
            "contractions": ("Uses contractions", None, "essay.md:5"),
            "oxford-comma": ("Uses the Oxford comma", None, "essay.md:7"),
            "person": ("Writes as we", None, "essay.md:5"),
            "sentence-length": ("Sentences run a median 12 words, middle half 7-14", None,
                                "essay.md:5"),
            "paragraph-length": ("Paragraphs run a median 2 sentences (1-3)", None, "essay.md:5"),
            "lists": ("Mostly paragraphs; lists are rare", "3 list items carry 10% of 163 words",
                      "essay.md:11"),
            "spelling": ("British spelling",
                         "2 of 2 spelling markers are British (colour, organise)", "essay.md:19"),
            "quotes": (None, "no double quote marks", "essay.md:5"),
            "exclamations": (None, "no exclamation marks in 163 words", "essay.md:5"),
            "emoji": (None, "no emoji in 163 words", "essay.md:5"),
        }
        self.assertEqual(sorted(c), sorted(expected))
        for mid, (trait, what, where) in expected.items():
            with self.subTest(measure=mid):
                self.assertEqual(c[mid]["trait"], trait)
                if what:
                    self.assertEqual(c[mid]["what"], what)
                self.assertEqual(c[mid]["where"], where)
        self.assertEqual(c["dashes"]["counts"]["spaced em dash"], 2)
        self.assertEqual(c["contractions"]["counts"], {"contracted": 8, "spelled out": 0,
                                                       "words": 163})
        self.assertEqual(c["oxford-comma"]["counts"], {"with": 2, "without": 0})
        self.assertEqual(c["sentence-length"]["counts"]["sentences"], 15)

    def test_pasted_text(self):
        data, c = self.measure("-", stdin="Great news! We shipped it — finally. Colour me happy!\n")
        self.assertEqual(c["exclamations"]["counts"], {"exclamations": 2})
        self.assertEqual(c["exclamations"]["where"], "pasted")
        self.assertEqual(c["spelling"]["counts"], {"British": 1, "American": 0})

    def test_measure_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy(SAMPLES / "essay.md", tmp)
            out, err, code = run(VOICE_PY, "measure", "essay.md", cwd=tmp)
            self.assertEqual(code, 0, err)
            self.assertEqual(os.listdir(tmp), ["essay.md"])
            self.assertIn("nothing written", out)

    def test_measure_usage(self):
        out, err, code = run(VOICE_PY, "measure", "missing.md")
        self.assertEqual(code, 2)
        self.assertIn("no such file", err)
        out, err, code = run(VOICE_PY, "measure")
        self.assertEqual(code, 2)

    def test_heading_styles(self):
        cases = {"Getting started with Quillbox": "sentence case",
                 "Getting Started With Quillbox": "title case",
                 "getting started": "lowercase", "GETTING STARTED": "all caps",
                 "Install": None, "Using Quillbox": None,
                 "How to use the API": "sentence case"}
        for text, style in cases.items():
            with self.subTest(text=text):
                self.assertEqual(voice.heading_style(text), style)


if __name__ == "__main__":
    unittest.main()
