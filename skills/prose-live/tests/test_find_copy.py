"""find_copy.py: file listing, classification and string extraction."""

import json
import tempfile
import textwrap
import unittest
from pathlib import Path

from helpers import (FIND_COPY, HAS_GIT, PROJECT, TempProject, git, in_git_tree, run)

import find_copy

EXPECTED_ROWS = [
    {"kind": "ui", "path": "locales/de.po", "strings": 6, "words": 20},
    {"kind": "ui", "path": "locales/en.json", "strings": 7, "words": 21},
    {"kind": "ui", "path": "src/components/SignupCard.tsx", "strings": 10, "words": 45},
    {"kind": "docs", "path": "README.md", "strings": 3, "words": 21},
    {"kind": "docs", "path": "docs/getting-started.md", "strings": 9, "words": 42},
    {"kind": "email", "path": "emails/welcome.html", "strings": 7, "words": 42},
]


def extract_pairs(path):
    return [(r["line"], r["text"]) for r in find_copy.extract(str(path))]


def write(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(text), encoding="utf-8")
    return p


class Listing(unittest.TestCase):

    def test_walk_lists_copy_and_skips_ignored_folders(self):
        with TempProject() as root:
            if in_git_tree(root):
                self.skipTest("temp folder is inside a git work tree")
            out, err, code = run(FIND_COPY, root, "--json")
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out), EXPECTED_ROWS)

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_git_listing_honours_gitignore(self):
        with TempProject() as root:
            write(root, ".gitignore", "drafts/\n")
            write(root, "drafts/launch.md", "A draft that git ignores.\n")
            git(root, "init", "-q")
            out, err, code = run(FIND_COPY, root, "--json")
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads(out), EXPECTED_ROWS)

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_changed_lists_modified_and_untracked_files(self):
        with TempProject(git_init=True) as root:
            p = root / "locales" / "en.json"
            p.write_text(p.read_text(encoding="utf-8").replace("Start writing", "Start a note"),
                         encoding="utf-8")
            write(root, "docs/faq.md", "# Questions\n\nAsk anything.\n")
            (root / "README.md").unlink()
            out, err, code = run(FIND_COPY, root, "--changed", "--json")
            self.assertEqual(code, 0, err)
            self.assertEqual([r["path"] for r in json.loads(out)],
                             ["locales/en.json", "docs/faq.md"])

    def test_changed_outside_git_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            if in_git_tree(tmp):
                self.skipTest("temp folder is inside a git work tree")
            out, err, code = run(FIND_COPY, tmp, "--changed")
            self.assertEqual(code, 2)
            self.assertIn("--changed needs a git work tree", err)

    def test_kind_filter_and_table(self):
        with TempProject() as root:
            out, err, code = run(FIND_COPY, root, "--kind", "ui")
            self.assertEqual(code, 0, err)
            lines = out.splitlines()
            self.assertEqual(lines[0].split(), ["KIND", "PATH", "STRINGS", "WORDS"])
            self.assertEqual([l.split()[1] for l in lines[1:-1]],
                             ["locales/de.po", "locales/en.json", "src/components/SignupCard.tsx"])
            self.assertEqual(lines[-1], "3 files, 23 strings, about 86 words")

    def test_output_is_deterministic(self):
        with TempProject() as root:
            first = run(FIND_COPY, root)[0]
            self.assertEqual(first, run(FIND_COPY, root)[0])

    def test_missing_root(self):
        out, err, code = run(FIND_COPY, "no/such/folder")
        self.assertEqual(code, 2)
        self.assertIn("not a directory", err)

    @unittest.skipUnless(HAS_GIT, "git not installed")
    def test_subfolder_root_keeps_its_folder_context(self):
        with TempProject(git_init=True) as root:
            out, err, code = run(FIND_COPY, root / "emails", "--json")
            self.assertEqual(code, 0, err)
            self.assertEqual([(r["kind"], r["path"]) for r in json.loads(out)],
                             [("email", "welcome.html")])


class Classify(unittest.TestCase):

    CASES = [
        ("locales/en.json", "ui"),
        ("src/i18n/fr-CA.yaml", "ui"),
        ("config/settings.json", None),
        ("package.json", None),
        ("app/en.json", "ui"),
        ("po/de.po", "ui"),
        ("ios/en.lproj/Localizable.strings", "ui"),
        ("src/main/resources/messages_fr.properties", "ui"),
        ("src/main/resources/application.properties", None),
        ("src/components/Button.tsx", "ui"),
        ("src/components/Button.ts", None),
        ("src/App.vue", "ui"),
        ("README.md", "docs"),
        ("packages/core/CHANGELOG.md", "docs"),
        ("docs/guide/install.md", "docs"),
        ("notes/ideas.md", "docs"),
        ("LICENSE.md", None),
        ("requirements.txt", None),
        ("notes.txt", None),
        ("docs/notes.txt", "docs"),
        ("blog/2026-01-launch.md", "marketing"),
        ("site/docs/intro.md", "docs"),
        ("docs/blog/post.md", "marketing"),
        ("index.html", "marketing"),
        ("public/pricing.html", "marketing"),
        ("src/templates/card.html", "ui"),
        ("app/(marketing)/page.tsx", "marketing"),
        ("pages/index.tsx", "marketing"),
        ("emails/welcome.tsx", "email"),
        ("templates/email-reset.hbs", "email"),
        ("newsletter.mjml", "email"),
        ("app/views/reset_email.html", "email"),
        ("locales/email.json", "ui"),
    ]

    def test_paths(self):
        for rel, kind in self.CASES:
            with self.subTest(rel=rel):
                self.assertEqual(find_copy.classify(rel), kind)

    def test_skipped(self):
        for rel in ("node_modules/a/b.md", "vendor/x.html", "dist/a.html", "tests/fixtures/a.md",
                    "src/Button.test.tsx", "src/Button.stories.tsx", "yarn.lock",
                    "pnpm-lock.yaml", "img/logo.png", ".prose/voice.md", "a/.venv/x.md"):
            with self.subTest(rel=rel):
                self.assertTrue(find_copy.skipped(rel))
        self.assertFalse(find_copy.skipped("docs/testing.md"))

    def test_man_page_needs_roff_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            man = write(tmp, "man/tool.1", ".TH TOOL 1\n.SH NAME\ntool \\- sync notes\n")
            other = write(tmp, "data/run.1", "not a manual page\n")
            self.assertEqual(find_copy.classify("man/tool.1", str(man)), "docs")
            self.assertIsNone(find_copy.classify("data/run.1", str(other)))


class ExtractFixtureProject(unittest.TestCase):

    def test_locale_json(self):
        self.assertEqual(extract_pairs(PROJECT / "locales/en.json"), [
            (3, "Quillbox"),
            (4, "Seamlessly sync your notes across every device."),
            (5, "Save"),
            (6, "Saved {count, plural, one {# note} other {# notes}}"),
            (12, "Create your account"),
            (13, "Start writing"),
            (14, "Welcome back, {name}!"),
        ])

    def test_po(self):
        self.assertEqual(extract_pairs(PROJECT / "locales/de.po"), [
            (9, "Konto erstellen"),
            (12, "Start writing"),          # empty msgstr: msgid
            (16, "Delete note"),            # fuzzy: msgid
            (21, "Eine Notiz"),
            (22, "{count} Notizen"),
            (24, "It is important to note that drafts are kept for 30 days."),
        ])

    def test_tsx(self):
        self.assertEqual(extract_pairs(PROJECT / "src/components/SignupCard.tsx"), [
            (11, "Sign up"),
            (12, "Create your account"),
            (14, "Welcome back, {name}! Your notes stay private by default."),
            (17, "Your display name"),
            (18, "A notebook open on a desk"),
            (19, "We will never share your address."),
            (20, "Show details"),
            (22, "Start writing"),
            (24, "Our editor is built in order to keep you writing."),
            (25, "Read the terms"),
        ])

    def test_markdown(self):
        rows = find_copy.extract(str(PROJECT / "docs/getting-started.md"))
        self.assertEqual([(r["line"], r["text"], r["block"]) for r in rows], [
            (5, "Getting started", "heading"),
            (7, "Quillbox keeps your notes in plain files. Install it, then open a folder.",
             "paragraph"),
            (14, "Install", "heading"),
            (16, "Download the installer for your system.", "list"),
            (17, "Run it and follow the prompts.", "list"),
            (19, "It's worth noting that the first sync can take a minute.", "paragraph"),
            (21, "Plan", "table"),
            (21, "Price", "table"),
            (23, "Free", "table"),
        ])

    def test_email_template(self):
        self.assertEqual(extract_pairs(PROJECT / "emails/welcome.html"), [
            (4, "Welcome to Quillbox"),
            (11, "Welcome, {{first_name}}"),
            (12, "Thanks for signing up. Your first notebook is ready."),
            (13, "Questions? Reply to this email and a person will answer."),
            (14, "Open Quillbox"),
            (14, "Open your notebook"),
            (15, "We can't wait to see what you write. The future of notes is here."),
        ])

    def test_extract_cli(self):
        out, err, code = run(FIND_COPY, "extract", PROJECT / "locales/en.json")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines()[0], "3\tQuillbox")

    def test_extract_unsupported(self):
        out, err, code = run(FIND_COPY, "extract", PROJECT / "src/utils/format.ts")
        self.assertEqual(code, 2)
        self.assertIn("unsupported file type", err)


class ExtractFormats(unittest.TestCase):

    def check(self, rel, text, expected):
        with tempfile.TemporaryDirectory() as tmp:
            p = write(tmp, rel, text)
            self.assertEqual(extract_pairs(p), expected)

    def test_yaml(self):
        self.check("config/locales/en.yml", """\
            # comment
            en:
              greeting: "Hello, %{name}!"
              plain: Plain value here
              quoted: 'It''s ready'
              multi: |
                First line of block
                second line
              count: 3
              flag: true
              list:
                - First item
                - "Second item"
              url: https://example.com
              id: settings_title
            """, [(3, "Hello, %{name}!"), (4, "Plain value here"), (5, "It's ready"),
                  (7, "First line of block second line"), (12, "First item"),
                  (13, "Second item")])

    def test_apple_strings(self):
        self.check("en.lproj/Localizable.strings", """\
            /* Title of the main screen */
            "main.title" = "Your notes";
            // "commented" = "Not this";
            "delete.confirm" = "Delete \\"%@\\"?";
            """, [(2, "Your notes"), (4, 'Delete "%@"?')])

    def test_stringsdict(self):
        self.check("Localizable.stringsdict", """\
            <plist><dict><key>notes_count</key><dict>
            <key>NSStringLocalizedFormatKey</key><string>%#@notes@</string>
            <key>notes</key><dict>
            <key>NSStringFormatSpecTypeKey</key><string>NSStringPluralRuleType</string>
            <key>NSStringFormatValueTypeKey</key><string>d</string>
            <key>one</key><string>%d note</string>
            <key>other</key><string>%d notes</string>
            </dict></dict></dict></plist>
            """, [(6, "%d note"), (7, "%d notes")])

    def test_arb_skips_metadata(self):
        self.check("l10n/app_en.arb", """\
            {
              "@@locale": "en",
              "hello": "Hello {name}",
              "@hello": {"description": "Greeting on the home screen"}
            }
            """, [(3, "Hello {name}")])

    def test_xliff_target_else_source(self):
        self.check("messages.xlf", """\
            <xliff version="1.2"><file><body>
            <trans-unit id="a"><source>Save changes</source><target>Speichern</target></trans-unit>
            <trans-unit id="b">
              <source>Hi <x id="NAME" equiv-text="{{ name }}"/>, welcome</source>
              <target/>
            </trans-unit>
            </body></file></xliff>
            """, [(2, "Speichern"), (4, "Hi {{ name }}, welcome")])

    def test_properties(self):
        self.check("messages_fr.properties", """\
            # comment
            app.title=Quillbox pour tous
            app.long = Une phrase \\
                sur deux lignes
            app.unicode=Caf\\u00e9 ouvert
            app.url=https://example.com
            """, [(2, "Quillbox pour tous"), (3, "Une phrase sur deux lignes"),
                  (5, "Café ouvert")])

    def test_resx(self):
        self.check("Strings.resx", """\
            <root>
              <data name="Greeting" xml:space="preserve"><value>Good morning</value></data>
              <data name="Icon" type="System.Drawing.Bitmap"><value>AAAA</value></data>
            </root>
            """, [(2, "Good morning")])

    def test_vue_template_only(self):
        self.check("Card.vue", """\
            <template>
              <div :title="dynamic" title="Static tip">
                <p>Hello {{ user.name }}, you have <b>{{ n }}</b> notes.</p>
                <button @click="save">Save &amp; close</button>
              </div>
            </template>
            <script>
            export default { data() { return { msg: "<p>Not this</p>" } } }
            </script>
            """, [(2, "Static tip"), (3, "Hello {{ user.name }}, you have {{ n }} notes."),
                  (4, "Save & close")])

    def test_svelte_blocks_split_text(self):
        self.check("Card.svelte", """\
            <script>
              let name = "Not this";
            </script>
            {#if name}
              <p>Hi {name}, welcome back</p>
            {:else}
              <p>Sign in to continue</p>
            {/if}
            <style>p { color: red; }</style>
            """, [(5, "Hi {name}, welcome back"), (7, "Sign in to continue")])

    def test_jsx_code_is_not_copy(self):
        self.check("Panel.jsx", """\
            const rows = items.filter((x) => x.count < limit && x.open);
            export function Panel({ items }) {
              if (items.length > 3) {
                return null;
              }
              return (
                <>
                  <h3>Recent notes</h3>
                  {ready && <span>Few notes left</span>}
                  {items.length === 0 ? <p>No notes yet</p> : <List items={items} />}
                  <pre>{`not copy`}</pre>
                  Run <code>quillbox sync</code> to refresh.
                </>
              );
            }
            """, [(8, "Recent notes"), (9, "Few notes left"), (10, "No notes yet"),
                  (12, "Run `quillbox sync` to refresh.")])

    def test_rst(self):
        self.check("guide.rst", """\
            Title here
            ==========

            A paragraph of text
            over two lines.

            .. code-block:: python

               print("no")

            Example::

                literal block

            Done.
            """, [(1, "Title here"), (4, "A paragraph of text over two lines."),
                  (11, "Example:"), (15, "Done.")])

    def test_roff(self):
        self.check("man/tool.1", """\
            .TH TOOL 1
            .SH NAME
            tool \\- sync notes
            .SH DESCRIPTION
            .B tool
            copies your notes
            to the server.
            .PP
            It never \\fBdeletes\\fR files.
            """, [(2, "NAME"), (3, "tool - sync notes"), (4, "DESCRIPTION"),
                  (5, "tool copies your notes to the server."), (9, "It never deletes files.")])

    def test_markdown_skips_code_front_matter_and_comments(self):
        self.check("doc.md", """\
            ---
            title: Not copy
            ---
            Intro line.

            <!-- a comment
            over lines -->

                indented code

            ~~~
            fenced code
            ~~~

            [ref]: https://example.com
            > Quoted text
            """, [(4, "Intro line."), (16, "Quoted text")])

    def test_copy_value_filter(self):
        for value in ("https://example.com", "/settings", "settings_title", "app.title",
                      "dark-mode", "camelCase", "12px", "{count}", "%s", "", "true",
                      "someone@example.invalid"):
            with self.subTest(value=value):
                self.assertFalse(find_copy.is_copy_value(value))
        for value in ("Save", "OK", "Sign-in failed", "Hello {name}", "3 notes"):
            with self.subTest(value=value):
                self.assertTrue(find_copy.is_copy_value(value))


if __name__ == "__main__":
    unittest.main()
