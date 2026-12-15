"""voice-trial and voice-write: trials run on a copy, write only after a full yes, refusals."""

import json
import os
import shutil
import stat
import unittest

from helpers import VOICE
from onpage_helpers import Session, ask, make_project

import onpage_source as source  # noqa: E402

SKILL = VOICE.parent.parent.parent

TRAIT = "Opens on the decision, then gives the reason"
CALLS = [["add-evidence", "--trait", TRAIT, "--kind", "pick", "--applies-to", "docs",
          "--what", "chose the row that leads with the action", "--where", "signup:1",
          "--date", "2026-12-01"],
         ["instruct", "--text", "Keep buttons to two words.", "--date", "2026-12-01"]]


class Voice(unittest.TestCase):

    def setUp(self):
        self.tmp, self.root = make_project()
        self.prof = self.root / ".prose" / "voice.md"
        self.s = Session(self.root)

    def tearDown(self):
        self.s.stop()
        self.tmp.cleanup()

    def trial(self, calls):
        return self.s.cli("voice-trial", "--calls", "-", stdin=json.dumps(calls))

    def test_trial_then_write_after_yes(self):
        code, out, err = self.trial(CALLS)
        self.assertEqual(code, 0, err)
        self.assertFalse(self.prof.exists(), "a trial must not touch the profile")
        tid = out["trial"]
        self.assertTrue(out["diff"].startswith("--- .prose/voice.md\n+++ .prose/voice.md (trial)"))
        added = [l["text"] for it in out["items"] for l in it["lines"]]
        self.assertTrue(any(TRAIT in t for t in added))
        self.assertTrue(any("Keep buttons to two words." in t for t in added))
        self.assertTrue((self.root / ".prose" / "ui" / "trials" / tid / "voice.md").exists())
        code, _, err = self.s.cli("voice-write", "--trial", tid)
        self.assertEqual((code, err["error"]), (1, "no_approval"))
        st, _ = self.s.event({"type": "record", "trial": tid, "digest": out["digest"],
                              "drop": [2]})
        self.assertEqual(st, 200)
        code, _, err = self.s.cli("voice-write", "--trial", tid)
        self.assertEqual((code, err["error"]), (1, "no_approval"))
        self.assertIn(f"voice-trial --rebuild {tid}", err["message"])
        self.assertFalse(self.prof.exists())
        # the rebuild runs the same calls without item 2, for the same pick
        code, out, err = self.s.cli("voice-trial", "--rebuild", tid)
        self.assertEqual(code, 0, err)
        self.assertEqual(out["rebuilt_from"], tid)
        self.assertEqual([it["call"] for it in out["items"]], ["add-evidence"])
        self.assertNotIn("Keep buttons to two words.", out["diff"])
        self.assertEqual(self.s.overview()["trials"][tid]["phase"], "discarded")
        tid = out["trial"]
        st, _ = self.s.event({"type": "record", "trial": tid, "digest": out["digest"], "drop": []})
        self.assertEqual(st, 200)
        code, res, err = self.s.cli("voice-write", "--trial", tid)
        self.assertEqual(code, 0, err)
        trial_copy = self.root / ".prose" / "ui" / "trials" / tid / "voice.md"
        self.assertEqual(self.prof.read_bytes(), trial_copy.read_bytes())
        self.assertEqual(self.s.overview()["trials"][tid]["phase"], "written")
        self.assertIn(TRAIT, self.prof.read_text(encoding="utf-8"))
        self.assertNotIn("Keep buttons to two words.", self.prof.read_text(encoding="utf-8"))

    def test_one_item_per_call_and_whole_items_only(self):
        code, out, err = self.trial(CALLS)
        self.assertEqual(code, 0, err)
        items = out["items"]
        self.assertEqual([(it["n"], it["call"]) for it in items],
                         [(1, "add-evidence"), (2, "instruct")])
        self.assertEqual(items[0]["summary"], f'Evidence for "{TRAIT}": chose the row that '
                                              'leads with the action')
        self.assertEqual(items[1]["summary"], "Instruction: Keep buttons to two words.")
        tid, digest = out["trial"], out["digest"]
        # drop takes item numbers, each once, within the trial
        for drop in ([3], [0], [1, 1]):
            st, data = self.s.event({"type": "record", "trial": tid, "digest": digest,
                                     "drop": drop})
            self.assertEqual((st, data["error"]), (400, "invalid_event"), drop)
        # leaving out every item is not a record: the page sends discard-trial instead
        st, data = self.s.event({"type": "record", "trial": tid, "digest": digest,
                                 "drop": [1, 2]})
        self.assertEqual((st, data["error"]), (409, "phase"))
        self.assertIn("discard-trial", data["message"])
        st, _ = self.s.event({"type": "discard-trial", "trial": tid})
        self.assertEqual(st, 200)
        self.assertEqual(self.s.overview()["trials"][tid]["phase"], "discarded")
        code, _, err = self.s.cli("voice-trial", "--rebuild", tid)
        self.assertEqual((code, err["error"]), (1, "phase"))
        self.assertFalse(self.prof.exists())

    def test_take_points_a_record_with_items_left_out_at_rebuild(self):
        code, out, err = self.trial(CALLS)
        self.assertEqual(code, 0, err)
        self.s.event({"type": "record", "trial": out["trial"], "digest": out["digest"],
                      "drop": [1]})
        code, ev, err = self.s.cli("take", "--wait", "5")
        while code == 0 and ev["event"]["type"] != "record":
            code, ev, err = self.s.cli("take", "--wait", "5")
        self.assertEqual(ev["event"]["drop"], [1])
        self.assertTrue(ev["then"][0].endswith(f"voice-trial --rebuild {out['trial']}"),
                        ev["then"])

    def test_each_item_shows_only_the_real_lines_it_adds(self):
        # a first trial creates the profile: its title, blank lines, the "none yet"
        # skeleton and the special-section headings are structure, not lines of an item
        code, out, err = self.trial(CALLS)
        self.assertEqual(code, 0, err)
        texts = [[l["text"] for l in it["lines"]] for it in out["items"]]
        self.assertEqual(texts, [[f"## {TRAIT}", "Applies to: docs", "Record: 1 for, 0 against",
                                  "- 2026-12-01 pick: chose the row that leads with the action "
                                  "(signup:1)"], ['- "Keep buttons to two words." (2026-12-01)']])
        diff = out["diff"].split("\n")
        for it in out["items"]:
            for l in it["lines"]:
                self.assertIn("+" + l["text"], diff)
        self.assertIn("+# Voice profile", diff)
        self.assertIn("+## Instructions", diff)
        tid = out["trial"]
        self.s.event({"type": "record", "trial": tid, "digest": out["digest"], "drop": []})
        code, _, err = self.s.cli("voice-write", "--trial", tid)
        self.assertEqual(code, 0, err)
        # on an existing profile, a changed Samples line is a real line
        code, out, err = self.trial([["instruct", "--text", "Say you, not users.",
                                      "--date", "2026-12-02"]])
        self.assertEqual(code, 0, err)
        self.assertEqual([[l["text"] for l in it["lines"]] for it in out["items"]],
                         [['- "Say you, not users." (2026-12-02)']])
        # more evidence for an existing trait shows the changed count as removed and added
        code, out, err = self.trial([["add-evidence", "--trait", TRAIT, "--kind", "pick",
                                      "--what", "kept the action first", "--where", "signup:2",
                                      "--date", "2026-12-02"]])
        self.assertEqual(code, 0, err)
        it = out["items"][0]
        self.assertIn("Record: 2 for, 0 against", [l["text"] for l in it["lines"]])
        self.assertEqual(it["removed"], ["Record: 1 for, 0 against"])

    def test_profile_changed_underneath(self):
        code, out, err = self.trial(CALLS)
        tid = out["trial"]
        self.s.event({"type": "record", "trial": tid, "digest": out["digest"], "drop": []})
        self.prof.parent.mkdir(exist_ok=True)
        from helpers import VOICE_PY, run
        run(VOICE_PY, "instruct", "--text", "Never say users.", "--date", "2026-12-02",
            cwd=self.root)
        code, _, err = self.s.cli("voice-write", "--trial", tid)
        self.assertEqual((code, err["error"]), (1, "diverged"))
        self.assertIn("Never say users.", err["diff"])

    def test_refused_calls(self):
        for calls in ([["show"]], [["measure", "--file", "x"]],
                      [["instruct", "--text", "x", "--file", "other.md"]],
                      [["instruct", "--text", "x", "--dry-run"]], [], "nope"):
            code, _, err = self.trial(calls)
            self.assertEqual(code, 1, calls)
            self.assertIn(err["error"], ("call_refused", "bad_calls"), calls)

    def test_voice_refused_discards_the_trial(self):
        # a profile whose Record line disagrees with its evidence: voice.py refuses to write
        self.prof.parent.mkdir(exist_ok=True)
        shutil.copy(VOICE / "mismatch.md", self.prof)
        before = self.prof.read_bytes()
        trait = None
        for line in before.decode("utf-8").splitlines():
            if line.startswith("## "):
                trait = line[3:].strip()
                break
        code, _, err = self.trial([["add-evidence", "--trait", trait, "--kind", "pick",
                                    "--what", "another pick", "--where", "x:1",
                                    "--date", "2026-12-01"]])
        self.assertEqual((code, err["error"]), (1, "voice_refused"), err)
        self.assertEqual(err["call"], 1)
        self.assertTrue(err["stderr"])
        self.assertEqual(self.prof.read_bytes(), before)
        trials = self.root / ".prose" / "ui" / "trials"
        self.assertEqual([p.name for p in trials.iterdir()] if trials.exists() else [], [])

    def written_profile(self):
        """A profile with one trait, written by voice.py on the real file."""
        from helpers import VOICE_PY, run
        self.prof.parent.mkdir(exist_ok=True)
        out, err, code = run(VOICE_PY, *CALLS[0], cwd=self.root)
        self.assertEqual(code, 0, err)

    def approved_trial(self, calls):
        code, out, err = self.trial(calls)
        self.assertEqual(code, 0, err)
        st, _ = self.s.event({"type": "record", "trial": out["trial"], "digest": out["digest"],
                              "drop": []})
        self.assertEqual(st, 200)
        return out["trial"]

    def test_diverged_writes_nothing(self):
        tid = self.approved_trial(CALLS)
        from helpers import VOICE_PY, run
        self.prof.parent.mkdir(exist_ok=True)
        run(VOICE_PY, "instruct", "--text", "Never say users.", "--date", "2026-12-02",
            cwd=self.root)
        before = self.prof.read_bytes()
        code, _, err = self.s.cli("voice-write", "--trial", tid)
        self.assertEqual((code, err["error"]), (1, "diverged"))
        self.assertEqual(self.prof.read_bytes(), before, "a refusal must write nothing")
        self.assertEqual(self.s.overview()["trials"][tid]["phase"], "approved")

    def test_refusal_midway_writes_nothing(self):
        # call 1 would succeed on the real profile, call 2 is refused there: the profile
        # must not keep call 1's line
        self.written_profile()
        tid = self.approved_trial([["instruct", "--text", "Say you, not users.",
                                    "--date", "2026-12-02"],
                                   ["add-evidence", "--trait", TRAIT, "--kind", "pick",
                                    "--what", "another pick", "--where", "x:1",
                                    "--date", "2026-12-02"]])
        text = self.prof.read_text(encoding="utf-8")
        self.prof.write_text(text.replace("Record: 1 for, 0 against",
                                          "Record: 3 for, 0 against"), encoding="utf-8")
        before = self.prof.read_bytes()
        code, _, err = self.s.cli("voice-write", "--trial", tid)
        self.assertEqual((code, err["error"]), (1, "voice_refused"), err)
        self.assertEqual(err["call"], 2)
        self.assertEqual(self.prof.read_bytes(), before, "a refusal must write nothing")

    def test_write_keeps_bom_line_endings_and_mode(self):
        self.written_profile()
        text = self.prof.read_text(encoding="utf-8")
        self.prof.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8"))
        os.chmod(self.prof, 0o640)
        tid = self.approved_trial([["instruct", "--text", "Say you, not users.",
                                    "--date", "2026-12-02"]])
        code, res, err = self.s.cli("voice-write", "--trial", tid)
        self.assertEqual(code, 0, err)
        data = self.prof.read_bytes()
        self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
        self.assertIn(b"Say you, not users.", data)
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))
        self.assertEqual(stat.S_IMODE(os.stat(self.prof).st_mode), 0o640)
        self.assertTrue((self.root / ".prose" / "ui" / "trials" / tid / "written.json").exists())
        self.assertEqual(self.s.overview()["trials"][tid]["phase"], "written")

    def test_new_trait_note_agrees_with_recording(self):
        prof = {"traits": [{"rule": TRAIT, "record": {"for": 1, "against": 0},
                            "applies_to": ["docs"]}]}
        note = source.line_note(f"## {TRAIT}", prof)
        said = ("prose follows it in docs from the next job; the bench holds it fixed once it "
                "has at least 2 for and more for than against.")
        self.assertTrue(note.endswith(said), note)
        recording = (SKILL / "references" / "recording.md").read_text(encoding="utf-8")
        self.assertIn("This trait rests on one choice. " + said[0].lower() + said[1:],
                      recording)

    def test_info_keeps_the_candidates(self):
        items = [{"id": "c1", "trait": "Short plain sentences", "applies_to": ["docs"],
                  "evidence": ["Keep every note in one place."], "strength": "thin"}]
        code, _, err = self.s.cli("candidates", "--file", "-",
                                  stdin=json.dumps({"words": 140, "items": items}))
        self.assertEqual(code, 0, err)
        code, info, err = self.s.cli("info")
        self.assertEqual(code, 0, err)
        self.assertEqual([i["id"] for i in info["candidates"]["items"]], ["c1"])


class Close(unittest.TestCase):
    """close reports what the session wrote, with the server up or down."""

    def setUp(self):
        self.tmp, self.root = make_project()
        self.s = Session(self.root)

    def tearDown(self):
        self.s.stop()
        self.tmp.cleanup()

    def trial(self, calls, approve=True):
        code, out, err = self.s.cli("voice-trial", "--calls", "-", stdin=json.dumps(calls))
        self.assertEqual(code, 0, err)
        if approve:
            st, _ = self.s.event({"type": "record", "trial": out["trial"],
                                  "digest": out["digest"], "drop": []})
            self.assertEqual(st, 200)
        return out["trial"]

    def written_and_applied(self):
        written = self.trial(CALLS)
        code, _, err = self.s.cli("voice-write", "--trial", written)
        self.assertEqual(code, 0, err)
        ask(self.s, count=3)
        self.s.take(after=0, wait=0.2)
        code, out, err = self.s.cli("propose", "--pick", "p1", "--text", "Make an account",
                                    "--at", "src/components/SignupCard.tsx:12")
        self.assertEqual(code, 0, err)
        st, _ = self.s.event({"type": "approve", "proposal": out["proposal"],
                              "digest": out["digest"]})
        self.assertEqual(st, 200)
        code, _, err = self.s.cli("apply", "--proposal", out["proposal"])
        self.assertEqual(code, 0, err)
        return written, out["proposal"]

    def test_approved_trials_are_listed_apart_from_written_ones(self):
        written, xid = self.written_and_applied()
        approved = self.trial([["instruct", "--text", "Say you, not users.",
                                "--date", "2026-12-02"]])
        shown = self.trial([["instruct", "--text", "Never say utilize.",
                             "--date", "2026-12-02"]], approve=False)
        code, out, err = self.s.cli("close")
        self.assertEqual(code, 0, err)
        self.assertTrue(out["server_answered"])
        self.assertEqual(out["trials_written"], [written])
        self.assertEqual(out["trials_not_written"], [approved])
        self.assertEqual(out["abandoned"], [{"trial": shown, "phase": "shown"}])
        self.assertEqual([a["proposal"] for a in out["applied"]], [xid])

    def test_server_down_rebuilds_from_the_log(self):
        written, xid = self.written_and_applied()
        self.s.stop()
        code, out, err = self.s.cli("close")
        self.assertEqual(code, 0, err)
        self.assertFalse(out["server_answered"])
        self.assertTrue(out["rebuilt_from_log"])
        self.assertEqual(out["applied"], [{"proposal": xid, "at": "src/components/SignupCard.tsx:12",
                                           "verified": False, "phase": "applied"}])
        self.assertEqual(out["trials_written"], [written])
        self.assertIn("session log", out["note"])

    def test_server_down_without_a_log_says_so(self):
        self.written_and_applied()
        self.s.stop()
        (self.root / ".prose" / "ui" / "log.jsonl").unlink()
        code, out, err = self.s.cli("close")
        self.assertEqual(code, 0, err)
        self.assertFalse(out["rebuilt_from_log"])
        self.assertIn("may be incomplete", out["note"])
        self.assertIn("trail --session", out["note"])


if __name__ == "__main__":
    unittest.main()
