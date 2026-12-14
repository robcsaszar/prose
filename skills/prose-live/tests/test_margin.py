"""margin.py: scanning extracted strings and mapping hits back to file:line."""

import re
import shutil
import tempfile
import textwrap
import unittest
from pathlib import Path

from helpers import (HAS_GIT, MARGIN, SCRIPTS, TempProject, git, run, snapshot)

# Hit lines without their hints: the hint text belongs to slop-scan.py.
EXPECTED = """\
README.md: summary - docs, channel docs: 0 debris, 0 flags, 0 notes

docs/getting-started.md:19: [FLAG/empty:noting] "It's worth noting"
docs/getting-started.md: summary - docs, channel docs: 0 debris, 1 flags, 0 notes

emails/welcome.html:15: [FLAG/empty:hopeful-close] 'The future of notes is here'
emails/welcome.html: summary - email, channel email: 0 debris, 1 flags, 0 notes

locales/de.po:24: [FLAG/empty:noting] 'It is important to note'
locales/de.po: summary - ui, channel docs: 0 debris, 1 flags, 0 notes

locales/en.json:4: [FLAG/sold:promo] 'Seamlessly'
locales/en.json: summary - ui, channel docs: 0 debris, 1 flags, 0 notes

src/components/SignupCard.tsx:24: [FLAG/empty:wordy] 'in order to'
src/components/SignupCard.tsx: summary - ui, channel docs: 0 debris, 1 flags, 0 notes

total: 6 files, 0 debris, 5 flags, 0 notes
"""

HINT = re.compile(r"^(\S+ \[(?:FLAG|DEBRIS)/[^\]]+\] .*?) - [^'\"]*$")


def strip_hints(out):
    return "\n".join(HINT.sub(r"\1", l) for l in out.split("\n"))


def write(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(text), encoding="utf-8")
    return p


class Margin(unittest.TestCase):

    def test_fixture_project(self):
        with TempProject() as root:
            out, err, code = run(MARGIN, cwd=root)
            self.assertEqual(err, "")
            self.assertEqual(strip_hints(out), EXPECTED)
            self.assertEqual(code, 1)

    def test_hints_are_kept(self):
        with TempProject() as root:
            out, _, _ = run(MARGIN, "locales/en.json", cwd=root)
            self.assertRegex(out, r"locales/en\.json:4: \[FLAG/sold:promo\] 'Seamlessly' - \S")

    def test_never_writes_project_files(self):
        with TempProject() as root:
            before = snapshot(root)
            run(MARGIN, cwd=root)
            self.assertEqual(snapshot(root), before)

    def test_line_mapping_across_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "locales/fr.json", """\
                {
                  "a": "Fine text",
                  "b": "https://example.com",

                  "c": "Another fine line",
                  "d": "Our world-class editor"
                }
                """)
            write(tmp, "Panel.tsx", """\
                export function Panel() {
                  return (
                    <div>
                      <p>Plain words</p>
                      <img alt="A cutting-edge chart" src="/a.png" />
                    </div>
                  );
                }
                """)
            out, err, code = run(MARGIN, "locales/fr.json", "Panel.tsx", cwd=tmp)
            self.assertEqual(code, 1, err)
            self.assertIn("locales/fr.json:6: [FLAG/sold:promo] 'world-class'", out)
            self.assertIn("Panel.tsx:5: [FLAG/sold:promo] 'cutting-edge'", out)

    def test_leading_markdown_markers_are_still_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "locales/en.json", '{\n  "a": "# Seamlessly fast",\n'
                                          '  "b": "> Moreover, it is world-class"\n}\n')
            out, err, code = run(MARGIN, "locales/en.json", cwd=tmp)
            self.assertIn("locales/en.json:2: [FLAG/sold:promo] 'Seamlessly'", out)
            self.assertIn("locales/en.json:3: [FLAG/sold:promo] 'world-class'", out)

    def test_markdown_is_scanned_directly(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "docs/a.md", """\
                # Setup

                ```
                Certainly! Here is a revised version.
                ```

                Moreover, the setup is quick.
                """)
            out, err, code = run(MARGIN, "docs/a.md", cwd=tmp)
            self.assertEqual(code, 1, err)
            self.assertIn("docs/a.md:7: [FLAG/empty:connective] 'Moreover,'", out)
            self.assertNotIn("DEBRIS", out)

    def test_debris_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "locales/en.json", '{\n  "done": "Saved. I hope this helps!"\n}\n')
            out, err, code = run(MARGIN, "locales/en.json", cwd=tmp)
            self.assertEqual(code, 2)
            self.assertIn("locales/en.json:2: [DEBRIS/unread:chat-closer] 'I hope this helps'", out)
            self.assertIn("1 debris", out)

    def test_channel_per_kind_and_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Arrows are legitimate in docs (ui -> docs channel), flagged in blog.
            write(tmp, "locales/en.json", '{\n  "path": "Open Settings → Sync"\n}\n')
            out, _, code = run(MARGIN, "locales/en.json", cwd=tmp)
            self.assertEqual(code, 0)
            self.assertIn("channel docs", out)
            out, _, code = run(MARGIN, "--channel", "blog", "locales/en.json", cwd=tmp)
            self.assertEqual(code, 1)
            self.assertIn("locales/en.json:2: [FLAG/elsewhere:arrows] '→'", out)

    def test_profile_allowances_pass_through(self):
        with TempProject() as root:
            write(root, ".prose/voice.md", """\
                # Voice profile

                Samples: none yet
                Calibrated: none yet

                ## Scanner allowances
                - empty:wordy: keeps "in order to" in UI copy (src/components/SignupCard.tsx:24)
                - unread:chat-closer: a profile cannot silence debris (pasted)
                """)
            out, err, code = run(MARGIN, "--profile", ".prose/voice.md",
                                 "src/components/SignupCard.tsx", cwd=root)
            self.assertEqual(code, 0, err)
            self.assertNotIn("in order to", out)
            write(root, "locales/en.json", '{\n  "x": "I hope this helps"\n}\n')
            out, err, code = run(MARGIN, "--profile", ".prose/voice.md", "locales/en.json",
                                 cwd=root)
            self.assertEqual(code, 2)
            self.assertIn("[DEBRIS/unread:chat-closer]", out)

    def test_bad_profile_is_a_usage_error(self):
        with TempProject() as root:
            write(root, "bad.md", "## Scanner allowances\n- no-such-rule: x\n")
            out, err, code = run(MARGIN, "--profile", "bad.md", cwd=root)
            self.assertEqual(code, 2)
            self.assertIn("unknown rule id", err)
            out, err, code = run(MARGIN, "--profile", "missing.md", cwd=root)
            self.assertEqual(code, 2)
            self.assertIn("no profile at missing.md", err)

    def test_unsupported_and_missing_paths(self):
        with TempProject() as root:
            out, err, code = run(MARGIN, "src/utils/format.ts", cwd=root)
            self.assertEqual(code, 2)
            self.assertIn("unsupported file type", err)
            out, err, code = run(MARGIN, "nope.md", cwd=root)
            self.assertEqual(code, 2)
            self.assertIn("no such file or folder", err)

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_changed_only(self):
        with TempProject(git_init=True) as root:
            p = root / "locales" / "en.json"
            p.write_text(p.read_text(encoding="utf-8").replace("Save\"", "Save it\""),
                         encoding="utf-8")
            out, err, code = run(MARGIN, "--changed", cwd=root)
            self.assertEqual(code, 1, err)
            self.assertEqual([l.split(":")[0] for l in out.splitlines() if "summary" in l],
                             ["locales/en.json"])
            out, err, code = run(MARGIN, "--changed", "README.md", "locales/en.json", cwd=root)
            self.assertEqual([l.split(":")[0] for l in out.splitlines() if "summary" in l],
                             ["locales/en.json"])

    def test_missing_prose_sibling(self):
        with tempfile.TemporaryDirectory() as tmp:
            scripts = Path(tmp) / "skills" / "prose-live" / "scripts"
            scripts.mkdir(parents=True)
            for name in ("margin.py", "find_copy.py"):
                shutil.copy(SCRIPTS / name, scripts / name)
            write(tmp, "a.md", "Text.\n")
            out, err, code = run(scripts / "margin.py", "a.md", cwd=tmp)
            self.assertEqual(code, 2)
            self.assertIn("install the prose skill alongside prose-live", err)

    def test_no_copy_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "main.go", "package main\n")
            out, err, code = run(MARGIN, cwd=tmp)
            self.assertEqual(code, 0)
            self.assertIn("no copy files to scan", err)


if __name__ == "__main__":
    unittest.main()
