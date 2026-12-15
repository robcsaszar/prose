"""The event queue: cursor delivery, order, busy picks, phases, restarts, presence, close."""

import json
import os
import threading
import time
import unittest

from onpage_helpers import Session, ask, make_project

import onpage_server  # noqa: E402


def proposal_msg(pick="p1", digest="d1"):
    return {"type": "proposal", "pick": pick, "file": "locales/en.json", "line": 12,
            "diff": "--- a\n+++ b\n", "digest": digest, "warnings": [], "related": [],
            "old_text": "Create your account", "new_text": "Make an account"}


class Events(unittest.TestCase):

    def setUp(self):
        self.tmp, self.root = make_project()
        self.s = Session(self.root)

    def tearDown(self):
        self.s.stop()
        self.tmp.cleanup()

    def to_bench(self, pid="p1", rows=3, text="Create your account"):
        st, data = ask(self.s, text=text, pid=pid, count=rows)
        self.assertEqual(st, 200, data)
        got = self.s.take(after=self.s.app.cursor, wait=1)
        self.assertEqual(got["status"], "event")
        st, data = self.s.agent_post({"type": "bench", "pick": pid, "medium": "docs", "mode": "full",
                                      "rows": [{"n": i, "name": f"Dir {i}", "text": f"Text {i}",
                                                "changed": "", "flags_kept": [], "scan": []}
                                               for i in range(1, rows + 1)]})
        self.assertEqual(st, 200, data)
        return got["event"]["seq"]

    def test_take_returns_the_ask_then_waits(self):
        st, data = ask(self.s)
        self.assertEqual(st, 200)
        got = self.s.take(after=0, wait=1)
        self.assertEqual(got["status"], "event")
        ev = got["event"]
        self.assertEqual(ev["type"], "ask")
        self.assertEqual(ev["seq"], data["seq"])
        self.assertEqual(ev["pick"]["text"], "Create your account")
        self.assertFalse(got["repeat"])
        self.assertEqual(self.s.overview()["picks"]["p1"]["phase"], "writing")
        t0 = time.monotonic()
        got = self.s.take(after=ev["seq"], wait=1)
        self.assertEqual(got["status"], "quiet")
        self.assertGreaterEqual(time.monotonic() - t0, 0.9)

    def test_an_unsaved_cursor_repeats_the_event(self):
        ask(self.s)
        first = self.s.take(after=0, wait=1)
        again = self.s.take(after=0, wait=1)
        self.assertEqual(again["event"]["seq"], first["event"]["seq"])
        self.assertTrue(again["repeat"])

    def test_order_and_keep_once_is_not_delivered(self):
        st, scan = self.s.page_post("/__prose/scan", {"medium": "docs", "blocks": [
            {"id": "b1", "text": "Seamlessly sync your notes."},
            {"id": "b2", "text": "Saved. I hope this helps!"}]})
        self.assertEqual(st, 200, scan)
        flag = scan["blocks"][0]["hits"][0]
        self.assertEqual((flag["rule"], flag["start"], flag["end"]), ("sold:promo", 0, 10))
        st, _ = self.s.event({"type": "margin", "hit": flag["hit"], "choice": "keep-once"})
        self.assertEqual(st, 200)
        st, _ = self.s.event({"type": "trait", "heading": "Writes okay", "action": "doubt",
                              "note": "not me"})
        st, _ = self.s.event({"type": "margin", "hit": flag["hit"], "choice": "fix"})
        st, _ = self.s.event({"type": "end"})
        types, after = [], 0
        while True:
            got = self.s.take(after=after, wait=0.2)
            if got["status"] != "event":
                break
            types.append((got["event"]["type"], got["event"].get("choice")))
            after = got["event"]["seq"]
        self.assertEqual(types, [("trait", None), ("margin", "fix"), ("end", None)])
        self.assertEqual(self.s.take(after=after, wait=0.2)["status"], "closed")
        self.assertEqual(len(self.s.overview()["keep_once"]), 1)
        st, again = self.s.page_post("/__prose/scan", {"medium": "docs", "blocks": [
            {"id": "x", "text": "Seamlessly sync your notes."}]})
        self.assertTrue(again["blocks"][0]["hits"][0].get("kept"))

    def test_busy_and_replace(self):
        ask(self.s, pid="p1")
        st, data = ask(self.s, text="Start writing", pid="p2")
        self.assertEqual((st, data["error"]), (409, "busy"))
        st, data = self.s.event({"type": "ask", "replace": True, "mode": "bench", "count": 3,
                                 "prompt": "", "pick": {"id": "p2", "text": "Start writing"}})
        self.assertEqual(st, 200, data)
        ov = self.s.overview()
        self.assertEqual(ov["picks"]["p1"]["phase"], "cancelled")
        self.assertEqual(ov["picks"]["p2"]["phase"], "asked")
        st, data = self.s.event({"type": "refine", "pick": "p1", "variant": 1, "prompt": "warmer"})
        self.assertEqual(st, 200, data)
        seen = []
        after = 0
        while True:
            got = self.s.take(after=after, wait=0.2)
            if got["status"] != "event":
                break
            seen.append(got["event"])
            after = got["event"]["seq"]
        self.assertEqual([e["type"] for e in seen], ["ask", "ask", "refine"])
        self.assertEqual(seen[0]["moot"], "pick cancelled")
        self.assertNotIn("moot", seen[1])
        self.assertEqual(seen[2]["moot"], "pick cancelled")

    def test_phase_rules(self):
        st, data = self.s.event({"type": "approve", "proposal": "x9", "digest": "d"})
        self.assertEqual((st, data["error"]), (409, "phase"))
        ask(self.s)
        st, data = self.s.event({"type": "refine", "pick": "p1", "variant": 1, "prompt": "x"})
        self.assertEqual((st, data["error"]), (409, "phase"))
        st, res = self.s.agent_post(proposal_msg(digest="right"))
        self.assertEqual(st, 200, res)
        xid = res["proposal"]
        st, data = self.s.event({"type": "approve", "proposal": xid, "digest": "stale"})
        self.assertEqual((st, data["error"]), (409, "changed"))
        st, data = self.s.event({"type": "decline", "proposal": xid})
        self.assertEqual(st, 200)
        st, data = self.s.event({"type": "approve", "proposal": xid, "digest": "right"})
        self.assertEqual((st, data["error"]), (409, "phase"))
        st, res = self.s.agent_post({"type": "trial", "pick": None, "diff": "+x\n", "digest": "td",
                                     "items": [], "calls": []})
        st, data = self.s.event({"type": "record", "trial": res["trial"], "digest": "nope",
                                 "drop": []})
        self.assertEqual((st, data["error"]), (409, "changed"))
        saved = json.loads((self.root / ".prose" / "ui" / "proposals" / f"{xid}.json")
                           .read_text(encoding="utf-8"))
        self.assertEqual(saved["phase"], "declined")

    def test_debris_and_samples_refusals(self):
        st, scan = self.s.page_post("/__prose/scan", {"medium": "docs", "blocks": [
            {"id": "b1", "text": "Done. I hope this helps!"}]})
        hit = scan["blocks"][0]["hits"][0]
        self.assertEqual(hit["severity"], "DEBRIS")
        for choice in ("allow-rule", "keep-phrase"):
            st, data = self.s.event({"type": "margin", "hit": hit["hit"], "choice": choice})
            self.assertEqual((st, data["error"]), (409, "debris_fix_only"))
        st, data = self.s.event({"type": "margin", "hit": hit["hit"], "choice": "ask-exception"})
        self.assertEqual(st, 200)
        blocks = [{"text": "I wrote this myself.", "url": "http://localhost/", "place": None}]
        st, data = self.s.event({"type": "samples", "blocks": blocks, "ai_free": False})
        self.assertEqual(st, 400)
        st, data = self.s.event({"type": "samples", "blocks": blocks})
        self.assertEqual(st, 400)
        st, data = self.s.event({"type": "samples", "blocks": blocks, "ai_free": True})
        self.assertEqual(st, 200)

    def test_restart_rebuilds_state(self):
        seq = self.to_bench()
        self.s.event({"type": "outcome", "pick": "p1", "choice": "variant", "variant": 2})
        st, res = self.s.agent_post(proposal_msg(digest="dg"))
        xid = res["proposal"]
        self.s.event({"type": "approve", "proposal": xid, "digest": "dg"})
        cursor = self.s.take(after=seq, wait=0.2)["event"]["seq"]
        self.s.take(after=cursor, wait=0.1)
        self.s.stop()
        with open(self.root / ".prose" / "ui" / "log.jsonl", "a", encoding="utf-8") as f:
            f.write("{not json\n")
        self.s.start()
        ov = self.s.overview()
        self.assertEqual(ov["picks"]["p1"]["phase"], "decided")
        self.assertEqual([r["text"] for r in ov["picks"]["p1"]["bench"]],
                         ["Text 1", "Text 2", "Text 3"])
        self.assertEqual(ov["proposals"][xid]["phase"], "approved")
        self.assertEqual(ov["cursor"], cursor)
        self.assertEqual(ov["corrupt_lines"], 1)
        got = self.s.take(after=cursor, wait=0.2)
        self.assertEqual(got["status"], "event")
        self.assertEqual(got["event"]["type"], "approve")
        st, res = self.s.agent_post(proposal_msg(digest="dg2"))
        self.assertNotEqual(res["proposal"], xid)

    def test_snapshot_gives_a_new_tab_the_pick_and_its_bench(self):
        # the overlay re-adopts an open pick from `pick` and reads `bench.rows`
        self.to_bench()
        st, res = self.s.agent_post(proposal_msg(digest="dg"))
        snap = self.s.app.snapshot()
        rec = snap["picks"]["p1"]
        self.assertEqual(rec["pick"]["text"], "Create your account")
        self.assertEqual(rec["pick"]["page"]["lang"], "en")
        self.assertEqual(rec["bench"]["medium"], "docs")
        self.assertEqual([r["n"] for r in rec["bench"]["rows"]], [1, 2, 3])
        self.assertIn("verified", snap["proposals"][res["proposal"]])
        st, _ = ask(self.s, text="Start writing", pid="p2", extra={"selection": None})
        self.assertIsNone(self.s.app.snapshot()["picks"]["p2"]["bench"])

    def test_blend_rows_past_four_can_be_refined_chosen_and_used(self):
        seq = self.to_bench(rows=4)
        st, _ = self.s.event({"type": "outcome", "pick": "p1", "choice": "blend",
                              "instruction": "1 with 3's ending"})
        self.assertEqual(st, 200)
        for n in (5, 6):
            st, data = self.s.agent_post({"type": "bench", "pick": "p1", "mode": "append",
                                          "rows": [{"n": n, "name": f"Blend {n}",
                                                    "text": f"Blend {n}", "changed": "",
                                                    "flags_kept": [], "scan": []}]})
            self.assertEqual(st, 200, data)
            if n == 5:
                st, data = self.s.event({"type": "outcome", "pick": "p1", "choice": "blend",
                                         "instruction": "again"})
                self.assertEqual(st, 200, data)
        st, data = self.s.event({"type": "refine", "pick": "p1", "variant": 6, "prompt": "warmer"})
        self.assertEqual(st, 200, data)
        self.s.take(after=seq, wait=0.2)
        st, data = self.s.agent_post({"type": "bench", "pick": "p1", "mode": "refine",
                                      "rows": [{"n": 6, "name": "Blend 6", "text": "Blend six",
                                                "changed": "", "flags_kept": [], "scan": []}]})
        self.assertEqual(st, 200, data)
        st, data = self.s.event({"type": "outcome", "pick": "p1", "choice": "variant",
                                 "variant": 6, "fit": {"6": {"now": None, "narrow": None}}})
        self.assertEqual(st, 200, data)
        st, data = self.s.event({"type": "use", "pick": "p1", "variant": 6})
        self.assertEqual(st, 200, data)
        # a row that does not exist is a phase conflict; out of range is still invalid
        st, data = self.s.event({"type": "outcome", "pick": "p1", "choice": "variant", "variant": 7})
        self.assertEqual((st, data["error"]), (409, "phase"))
        st, data = self.s.event({"type": "use", "pick": "p1", "variant": 7})
        self.assertEqual((st, data["error"]), (409, "phase"))
        for v in (0, 100):
            st, data = self.s.event({"type": "use", "pick": "p1", "variant": v})
            self.assertEqual((st, data["error"]), (400, "invalid_event"))

    def test_a_selection_may_sit_in_a_block_over_4000_characters(self):
        long = "Word " * 1000 + "Pick this sentence."
        sel = {"start": len(long) - 19, "end": len(long)}
        st, data = ask(self.s, text=long, extra={"selection": sel})
        self.assertEqual(st, 200, data)
        st, data = self.s.event({"type": "cancel", "pick": "p1"})
        st, data = ask(self.s, text=long, pid="p2")
        self.assertEqual((st, data["error"]), (400, "invalid_event"))
        for bad in ({"start": 0, "end": 4001}, {"start": 5, "end": 5},
                    {"start": len(long) - 3, "end": len(long) + 1}):
            st, data = ask(self.s, text=long, pid="p3", extra={"selection": bad})
            self.assertEqual((st, data["error"]), (400, "invalid_event"), bad)

    def test_answered_candidates_leave_the_snapshot(self):
        items = [{"id": "c1", "trait": "Short sentences", "applies_to": ["docs"],
                  "evidence": ["Saved."], "counts": {"sentences": 4}, "strength": "thin"}]
        st, _ = self.s.agent_post({"type": "voice-candidates", "words": 120, "items": items})
        self.assertEqual(st, 200)
        self.assertEqual(self.s.app.snapshot()["candidates"]["items"][0]["id"], "c1")
        st, _ = self.s.event({"type": "candidates", "items": [{"id": "c1", "action": "confirm"}]})
        self.assertEqual(st, 200)
        self.assertIsNone(self.s.app.snapshot()["candidates"])
        # the agent still sees what was answered, after a restart too
        self.assertEqual(self.s.overview()["candidates"]["items"][0]["trait"], "Short sentences")
        self.s.stop()
        self.s.start()
        self.assertIsNone(self.s.app.snapshot()["candidates"])
        self.assertTrue(self.s.overview()["candidates"]["answered"])
        st, _ = self.s.agent_post({"type": "voice-candidates", "words": 90, "items": items})
        self.assertEqual(self.s.app.snapshot()["candidates"]["words"], 90)

    def test_presence(self):
        self.assertEqual(self.s.overview()["presence"], "away")
        done = threading.Event()

        def poll():
            self.s.take(after=0, wait=2)
            done.set()

        t = threading.Thread(target=poll)
        t.start()
        time.sleep(0.3)
        self.assertEqual(self.s.overview()["presence"], "listening")
        ask(self.s)
        done.wait(3)
        t.join()
        self.assertEqual(self.s.overview()["presence"], "busy")
        time.sleep(0.8)
        self.assertEqual(self.s.overview()["presence"], "away")

    def test_close_ends_polls_and_keeps_ten_histories(self):
        hist = self.root / ".prose" / "ui" / "history"
        hist.mkdir()
        for i in range(12):
            p = hist / f"old{i:02d}.jsonl"
            p.write_text("{}\n", encoding="utf-8")
            os.utime(p, (1_000_000 + i, 1_000_000 + i))
        ask(self.s)
        result = {}

        def poll():
            result["take"] = self.s.take(after=10_000, wait=20)

        t = threading.Thread(target=poll)
        t.start()
        time.sleep(0.3)
        code, out, err = self.s.cli("close")
        t.join(timeout=5)
        self.assertEqual(code, 0, err)
        self.assertEqual(result["take"]["status"], "closed")
        files = sorted(p.name for p in hist.iterdir())
        self.assertEqual(len(files), 10)
        self.assertIn("stest.jsonl", files)
        self.assertNotIn("old00.jsonl", files)
        self.assertIn('"type": "ask"', (hist / "stest.jsonl").read_text(encoding="utf-8"))
        self.assertFalse((self.root / ".prose" / "ui" / "log.jsonl").exists())
        self.assertFalse((self.root / ".prose" / "ui" / "session.json").exists())


if __name__ == "__main__":
    unittest.main()
