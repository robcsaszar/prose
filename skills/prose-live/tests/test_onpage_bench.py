"""bench: the row checks in the order bench documents, refine and blend rows, and rejections."""

import json
import unittest

from onpage_helpers import Session, ask, make_project

import onpage_source as source  # noqa: E402


def rows(*texts, names=None, **extra):
    names = names or [f"Way {i}" for i in range(1, len(texts) + 1)]
    out = []
    for n, t in zip(names, texts):
        r = {"name": n, "text": t, "changed": "plainer", "flags_kept": []}
        r.update(extra)
        out.append(r)
    return {"rows": out}


class Checks(unittest.TestCase):
    """check_bench on its own: each failure names its row."""

    CUR = "Create your account"

    def check(self, data, count=3, rejected=(), **kw):
        return source.check_bench(self.CUR, data["rows"], count, rejected, "docs", None, **kw)

    def refusal(self, data, **kw):
        with self.assertRaises(source.Refusal) as cm:
            self.check(data, **kw)
        return cm.exception

    def test_good_rows_come_back_scanned(self):
        out = self.check(rows("Make an account", "Sign up free", "Join now"))
        self.assertEqual([r["n"] for r in out], [1, 2, 3])
        self.assertEqual([r["scan"] for r in out], [[], [], []])

    def test_count(self):
        e = self.refusal(rows("Make an account", "Join now"))
        self.assertEqual(e.code, "count")

    def test_names(self):
        e = self.refusal(rows("A one", "A two", "A three",
                              names=["Plain", "Far too many words in it", "Short"]))
        self.assertEqual((e.code, e.extra["row"]), ("name", 2))
        e = self.refusal(rows("A one", "A two", "A three", names=["Plain", "plain", "Short"]))
        self.assertEqual(e.code, "name")
        e = self.refusal(rows("A one", "A two", "A three", names=["Plain", "Jokier", "Short"]),
                         rejected=["jokier"])
        self.assertEqual((e.code, e.extra["row"]), ("rejected_direction", 2))

    def test_duplicates(self):
        e = self.refusal(rows("Make an account", "Create  your account", "Join"))
        self.assertEqual((e.code, e.extra["row"]), ("duplicate", 2))
        e = self.refusal(rows("Join", "Make one", "Join"))
        self.assertEqual((e.code, e.extra["row"]), ("duplicate", 3))

    def test_fixed_strings(self):
        cur = "Saved {count} notes"
        with self.assertRaises(source.Refusal) as cm:
            source.check_bench(cur, rows("Kept {count} notes", "Kept your notes",
                                         "{count} saved")["rows"], 3, (), "docs", None)
        self.assertEqual((cm.exception.code, cm.exception.extra["row"]), ("fixed_strings", 2))
        self.assertEqual(cm.exception.extra["missing"], ["{count}"])

    def test_debris_and_flags(self):
        e = self.refusal(rows("Make an account", "Join now. I hope this helps!", "Sign up"))
        self.assertEqual((e.code, e.extra["row"]), ("debris", 2))
        e = self.refusal(rows("Make an account", "Seamlessly join", "Sign up"))
        self.assertEqual((e.code, e.extra["row"], e.extra["rule"]), ("unnamed_flag", 2,
                                                                     "sold:promo"))
        data = rows("Make an account", "Seamlessly join", "Sign up")
        data["rows"][1]["flags_kept"] = ["sold:promo"]
        e = self.refusal(data)
        self.assertEqual(e.code, "flag_not_named")
        data["rows"][1]["changed"] = "keeps sold:promo for the launch voice"
        out = self.check(data)
        self.assertEqual(out[1]["scan"][0]["rule"], "sold:promo")


class BenchFlow(unittest.TestCase):

    def setUp(self):
        self.tmp, self.root = make_project()
        self.s = Session(self.root)

    def tearDown(self):
        self.s.stop()
        self.tmp.cleanup()

    def bench(self, data, pick="p1"):
        return self.s.cli("bench", "--pick", pick, "--variants", "-", stdin=json.dumps(data))

    def test_full_refine_and_blend(self):
        s = self.s
        code, _, err = self.bench(rows("A", "B", "C"))
        self.assertEqual((code, err["error"]), (1, "phase"))
        ask(s, count=3)
        code, _, err = self.bench(rows("Make an account", "Sign up free", "Join now"))
        self.assertEqual((code, err["error"]), (1, "phase"), "a bench answers a taken ask")
        s.take(after=0, wait=0.2)
        code, out, err = self.bench(rows("Make an account", "Sign up free", "Join now"))
        self.assertEqual(code, 0, err)
        self.assertEqual(out["mode"], "full")
        self.assertEqual(s.overview()["picks"]["p1"]["phase"], "bench")
        code, _, err = self.bench(rows("Make an account", "Sign up free", "Join now"))
        self.assertEqual((code, err["error"]), (1, "phase"))
        st, _ = s.event({"type": "refine", "pick": "p1", "variant": 2, "prompt": "warmer"})
        self.assertEqual(st, 200)
        self.assertEqual(s.overview()["picks"]["p1"]["phase"], "refining")
        data = rows("Make an account", names=["Warmer"])
        data["rows"][0]["n"] = 2
        code, _, err = self.bench(data)
        self.assertEqual((code, err["error"]), (1, "duplicate"))
        data["rows"][0]["text"] = "Come on in"
        code, out, err = self.bench(data)
        self.assertEqual(code, 0, err)
        bench = s.overview()["picks"]["p1"]["bench"]
        self.assertEqual([r["text"] for r in bench], ["Make an account", "Come on in", "Join now"])
        st, _ = s.event({"type": "outcome", "pick": "p1", "choice": "blend",
                         "instruction": "the warmth of 2, short like 3"})
        self.assertEqual(st, 200)
        code, out, err = self.bench(rows("Join us", names=["Blend"]))
        self.assertEqual(code, 0, err)
        self.assertEqual(out["rows"][0]["n"], 4)
        self.assertEqual(len(s.overview()["picks"]["p1"]["bench"]), 4)

    def test_rejected_direction_from_profile(self):
        prof = self.root / ".prose" / "voice.md"
        from helpers import VOICE_PY, run
        out, err, code = run(VOICE_PY, "reject-direction", "--direction", "Jokier",
                             "--where", "signup:1", "--date", "2026-11-09", cwd=self.root)
        self.assertEqual(code, 0, err)
        self.assertTrue(prof.exists())
        ask(self.s, count=3)
        self.s.take(after=0, wait=0.2)
        code, _, err = self.bench(rows("A one", "A two", "A three",
                                       names=["Plain", "Jokier", "Short"]))
        self.assertEqual((code, err["error"], err.get("row")), (1, "rejected_direction", 2), err)


if __name__ == "__main__":
    unittest.main()
