<p align="center"><img src=".github/prose.png" width="400" alt="prose banner"/></p>

# prose

Two writing skills. `prose` drafts, reviews and rewrites text so it reads as if a person who knows the subject wrote it for this reader. `prose-live` works through the copy in your project with you and learns your voice from what you choose.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE) [![skills.sh](https://skills.sh/b/robcsaszar/prose)](https://skills.sh/robcsaszar/prose)

Both follow the [Agent Skills specification](https://agentskills.io/specification), so any agent that supports skills can use them.

## Installation

### npx skills
    npx skills add robcsaszar/prose

### Marketplace
    /plugin marketplace add robcsaszar/prose
    /plugin install robcsaszar-prose@prose

### Manually
Copy `skills/prose/` into your project's `.claude/skills/`. To use `prose-live`, copy `skills/prose-live/` next to it: it runs prose's scanner and reads prose's references from the sibling folder.

## prose

Give it a brief and it drafts. Give it text and it reviews, or reviews and rewrites. It works out the medium first (blog post, social post, email, chat message, documentation, fiction, landing page) because each one fails in different ways: uniform steps are right in a runbook and a tell in an essay.

Its checks are grouped by what the reader experiences, not by where a pattern came from:

| Category | The reader thinks |
|---|---|
| `unread` | Nobody read this before sending it |
| `sold` | I am being sold to |
| `steered` | I am being told how to react |
| `empty` | Nothing is being said |
| `hiding` | The writer is hiding |
| `heard` | I have read this sentence before |
| `flat` | Everything weighs the same |
| `elsewhere` | This was written for someone else |

Each check says when it does not apply, so ordinary writing is left alone.

Four failures are checked in every job: a claim with nothing behind it, a result buried under its setup, an ending that is a formula, and a promise wider than its fact. Facts are never invented. When the text cannot stand without a missing fact, such as the minimum version in a breaking change, the skill leaves an `[ADD: …]` marker. Every other open question goes in a short list for the author after the text.

A deterministic scanner, `scripts/slop-scan.py`, catches the mechanical tells: chat leftovers, stock phrases, typography, and structure measures such as sentence-length spread. Each hit reports as `category:rule`. Fenced and inline code are skipped. The exit codes are 0 for clean, 1 for flags and 2 for debris that must be fixed; debris can never be suppressed. The scanner has a golden-file test suite (`python3 skills/prose/tests/run-tests.py`, no dependencies). Most of its cases assert silence: a fixture of ordinary prose fails the suite if a rule starts flagging it.

## prose-live

An interactive copy session inside the project you have open. It finds the project's copy (locale and message files, JSX, TSX, Vue and HTML text, docs, marketing pages, email templates) and runs in three modes:

- **Variant bench.** Three or four rewrites of a string or paragraph, side by side. Each pushes one named direction the profile has not settled yet, such as plainer, shorter or warmer, and says what it changed. Your pick, blend or rejection becomes evidence.
- **Voice tuner.** Reads your samples or your corrections to its drafts and states what it found as checkable rules with counts and locations ("headings in sentence case: 14 of 14"). You confirm, edit or drop each one.
- **Margin scanner.** Runs prose's scanner over the files you changed, including copy inside JSON, `.po`, TSX and HTML, and maps every hit back to its `file:line`. For each hit you choose fix, keep once, or keep always.

The same three modes also run on the page, in your browser. Ask for UI mode ("prose-live --ui", "open the app and let me click the copy") and prose-live serves your running app, or a folder of static pages, through a local server that adds a small panel to each page. You click any text and ask for options or type a prompt. Each option is previewed in place on the page, with fit checks at your window's width and at phone width (extra lines, overflow, text cut off). When you choose one, the panel shows the diff for the exact source line, any copies that would fall out of sync (locale keys, tests, docs, translations), and a Write to file button. After the write, the page reloads and the panel confirms that the new text shows where you clicked. On the Page tab, every phrase the scanner flags is underlined where it sits; the Voice tab shows your profile and every line a choice would add, each of which you can leave out. The Glance tab shows your voice profile at a glance, one card per trait with its record and latest before and after, and the page's text styles from largest to smallest, each with a real string from the page and its longest line. The app's source is never changed to load the panel, and the server listens on 127.0.0.1 only.

Everything it learns goes into one file, `.prose/voice.md` at the project root, and only after you have seen the exact lines. prose reads that file at the start of every job, so a preference recorded in a session applies to the next draft. prose-live edits a project file only on a yes for that edit. It makes no network calls beyond your own machine and needs nothing beyond Python 3 and, for UI mode, a browser.

Its scripts have their own tests: `python3 -m unittest discover -s skills/prose-live/tests`.

## Acknowledgements

The checks were written from scratch, but the ideas behind them come from people who mapped this ground first:

- Wikipedia editors, [Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing) (CC BY-SA 4.0)
- Siqi Chen, [humanizer](https://github.com/blader/humanizer) (MIT)
- Anbeeld, [WRITING.md](https://github.com/Anbeeld/WRITING.md) (MIT)
- Apo Apostolov, [humanizer](https://github.com/apoapostolov/humanizer) (MIT)
- kadowcreates, [the-humanizer](https://github.com/kadowcreates/Humanizer) (MIT)
- Afanasiy, [unslop](https://github.com/asavvin-pixel/unslop) (MIT)
- [tropes.fyi](https://tropes.fyi)
- Wondel.ai, [skills](https://github.com/wondelai/skills) (MIT): the technical-documentation, made-to-stick, storybrand-messaging and contagious skills informed the checks for docs, explanations, landing pages and shareable posts
- The style guides and books on clear writing by George Orwell, William Strunk Jr. and E. B. White, William Zinsser, Joseph M. Williams and Steven Pinker; the Google and Microsoft developer documentation style guides; plain-language guidance; and ASD-STE100 Simplified Technical English

The rest of my skills and agents are listed at [nhg.design/skills](https://nhg.design/skills).

## License
[MIT](LICENSE) © Rob Csaszar
