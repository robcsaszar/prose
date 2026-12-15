---
name: prose-live
description: "Runs an interactive copy session on the user-facing copy of the project the user has open (UI strings, locale and message files such as JSON, YAML, .po and .xliff, JSX, TSX, Vue and HTML text, docs, marketing pages, email templates), in the terminal or on the running app in the browser, and records the voice it learns in .prose/voice.md, the profile the prose skill reads. Use whenever the user wants to work through or polish the copy in a repo, see options for a button label, error message, heading or paragraph, teach or tune their voice and tone, check the copy they changed, have a wording preference remembered for next time, or edit the copy in the browser by clicking it on the running app (asked as 'prose-live --ui' or 'open the app and click the copy'), even if prose-live is never named. Don't use for a one-off draft, review or rewrite of text with no project around it (use prose), or for code comments, commit messages or translation."
license: MIT
---

# Prose live

A copy session works on the user's real files with the user at the table. Every choice they make is evidence, and evidence lands in `.prose/voice.md` only after they have seen the exact line and said yes. prose reads that file at the start of every job.

## Start every session here

1. Set `<skill-dir>` to the folder that holds this SKILL.md and build every script path from it; a path relative to the project fails under a plugin install.
2. Check that `<skill-dir>/../prose/scripts/slop-scan.py` exists. If it does not, tell the user that prose-live needs the prose skill installed beside it, in a `prose` folder next to this one, and stop.
3. Work from the project root (the git root if there is one, else the working directory) and run every command from there.
4. Run `voice.py show`. Exit 1 with `no profile at` means no profile yet. Exit 0 with lines under `problems:` means a profile problem: show the problems before any bench, and fix them as in When a step goes wrong. Hold every trait, rejected direction and instruction for the whole session.
5. Pick the mode from the table below. With no clear mode, run `find_copy.py`, show its table, and offer the three modes.

| The user brings | Mode |
|---|---|
| A string, paragraph or section to improve; a request for options; a margin hit to fix | Variant bench |
| Writing samples; a request to learn their voice; their edits to copy Claude proposed | Voice tuner |
| A request to check what they changed, or to scan the copy in some files | Margin scanner |
| A request to work on the copy in their running app or pages, in the browser; `--ui` is how the user may name it, not a script flag | UI mode |

Each file's kind sets its medium: ui and docs use `docs`, marketing uses `blog`, email uses `email`. Use that medium for `--channel`, for `--applies-to`, and to pick the section of `<skill-dir>/../prose/references/media.md`.

## Scripts

```bash
python3 <skill-dir>/scripts/find_copy.py [ROOT] [--kind ui|docs|marketing|email] [--changed] [--json]
python3 <skill-dir>/scripts/find_copy.py extract FILE [--json]   # one '<line>\t<text>' per string
python3 <skill-dir>/scripts/margin.py [--profile .prose/voice.md] [--channel auto|MEDIUM] [--changed] [--json] [PATH...]
python3 <skill-dir>/scripts/voice.py COMMAND [--file PATH] ...   # show, add-evidence, allow, reject-direction, instruct, samples, measure
python3 <skill-dir>/../prose/scripts/slop-scan.py --channel MEDIUM [--profile .prose/voice.md] FILE...
python3 <skill-dir>/scripts/onpage.py COMMAND ...   # UI mode; commands and exit codes in references/onpage.md
```

- find_copy.py: 0 success (no copy found included), 2 usage error or unreadable file.
- margin.py and slop-scan.py: 0 clean, 1 FLAGs, 2 DEBRIS or a usage error; read stderr before treating 2 as DEBRIS.
- voice.py: 0 success, 1 refused (file untouched), 2 usage error.
- Pass `--profile .prose/voice.md` only when that file exists; margin.py exits 2 on a missing profile.

## Variant bench

MANDATORY READ [`references/bench.md`](references/bench.md) before building the first bench of a session, together with `<skill-dir>/../prose/references/keep.md` and the medium's section of `media.md`.

1. Locate the target with `find_copy.py extract FILE` and quote it with its `file:line`. If extract exits 2 on the file type, read the string at its `file:line` directly and bench it the same way. Take its kind from that path's row in `find_copy.py --json`; a file with no row is docs.
2. Choose 3 or 4 directions from the axes the profile leaves open, never one under `## Rejected directions`.
3. Write one variant per direction. Every variant follows every settled trait whose `Applies to:` covers the medium and keeps what bench.md lists under What every variant keeps. Each must be one the user could plausibly prefer; a variant built to lose teaches nothing.
4. Write the variants, one per paragraph, to a file in a system temp folder, never under the project, and run slop-scan.py on it with the medium. Rework a variant on any DEBRIS, and on a FLAG unless its rule is the axis the variant tests or its catalogue Leave line applies (found as in Margin scanner step 3). Name a FLAG that stays in the what-changed line.
5. Show the bench in bench.md's format, with the current text as row 0.
6. Take the outcome, then go to Recording, and to Applying text if the wording changed.

Done when: every variant shown has a direction name, a what-changed line and a scan with no DEBRIS and no unnamed FLAG, and the outcome is recorded or declined.

## Voice tuner

Do not load bench.md, keep.md or media.md for this mode.

1. Gather samples, files or pasted. Ask once whether the user wrote them without AI help; leave out any they did not and any passage that reads machine-made, and say which.
2. Run `voice.py measure FILE...`. For pasted text, pass `-` and a quoted heredoc (`<<'EOF'`), which keeps `$`, backticks and quotes as typed. Each candidate carries the `trait`, `what` and `where` to record.
3. Read for what measure cannot count: openings, endings, words used and never used, register per medium.
4. Filter. A trait is a habit that would recur when this author writes on a different subject in the same medium. Facts about the subject (product names, prices, features), conventions a template or platform forces, and one-off choices fail that test; drop them: prose applies every trait to new text in that medium, so a product name would become a rule for unrelated writing. A naming rule the user states goes in `instruct`, in their words.
5. State the total word count. Under 300 words, or for a habit seen fewer than 3 times, mark the candidate thin and recommend holding it until more text confirms it.
6. Present the candidates numbered, each with the trait as a checkable rule, `Applies to:`, evidence with counts and a location, and solid or thin. The user confirms, edits or drops each by number.
7. Go to Recording with the confirmed candidates only, plus a `samples` call that says what was given.

For corrections, diff Claude's proposed version against the one the user kept; each change that points at a habit is a `correction` candidate for steps 4 to 7.

Done when: every candidate is confirmed, edited or dropped, and only confirmed ones reach Recording.

## Margin scanner

prose already scans markdown. This mode adds copy in other formats, mapped to `file:line`, and keep-always records.

1. Scope: the files the user names, else `--changed`. Outside a git work tree `--changed` exits 2, so ask for paths. `--changed` scans whole files, so report first the hits on lines in `git diff -U0 HEAD` or in an untracked file, then list the rest as already there.
2. Run margin.py, passing `--profile` as Scripts says.
3. Show each hit in place: `file:line`, the source line, the rule id and the hint. Before a verdict on a FLAG, search `<skill-dir>/../prose/references/catalogue.md` for the rule id, `Scanner:` lines included (`unread:chat-opener` sits under `unread:chat-wrapper`), and read only that entry, Leave line included.
4. Name the copy in scope that margin.py cannot see: strings in plain JS or TS calls (`toast("Saved")`, `t("key")`), React in `.js` files, story, test and vendor folders. Read it by hand if the user wants it covered.
5. Offer each hit three choices:
   - fix: open a bench on that line;
   - keep once: record nothing;
   - keep always: go to Recording; recording.md's table says when that is an allowance and when a trait. Never record an allowance to clear one hit; keep it once. An allowance turns the rule off in every later scan of every file, hiding the tell where it is real.
6. DEBRIS takes fix unless the rule's catalogue Leave line covers the hit, as with a quoted transcript. Then the user may leave that one hit in place: record nothing, since the scanner never suppresses DEBRIS, and tell them it shows on every scan. After the fixes, run margin.py again on the files that changed.

Done when: every hit has a choice, and the second run shows no DEBRIS apart from hits the user left in place, listed by `file:line`.

## UI mode

The user picks text on their running app or static pages, compares options in place with fit checks, and approves each write with a button; the agent answers through onpage.py. The bench, Recording and Applying text rules all hold.

MANDATORY READ [`references/onpage.md`](references/onpage.md) before the first onpage.py command of a session; load the other references where Variant bench and Recording say. Do not load onpage.md in the other modes.

1. Find the dev server URL in the project's scripts (the `dev` or `start` script and its port), or ask.
2. Run `onpage.py open --url URL`, or `--static PATH` for plain HTML files, and give the user the `url` it prints. Act on `gitignore_advice` only on the user's yes.
3. Run `onpage.py take --wait 90` in the foreground, with a shell timeout above the wait. Answer each event as onpage.md's event table says, then take again. After 3 `quiet` results in a row, with every event taken answered, tell the user the session stays open and that a message in chat resumes it, then end the turn. While no `take` runs, the page shows the agent as away; in the later turn, `open` with the same target resumes the session.
4. On `end` from the page, or when the user ends the session in chat, run `onpage.py close` and report its summary.

- End every `ask` and `refine` with `bench` or `say --problem`; a request left waiting blocks the next one.
- Say a write shows on the page only after a `verified` event says so.
- Never edit the app's source, config or headers to load the overlay; the proxy changes them in transit only.

Done when: every event taken has its answer, `close` has run, and the chat lists each file written, with what `verified` said, and each profile line recorded.

## Recording

MANDATORY READ [`references/recording.md`](references/recording.md) before the first voice.py write of a session.

1. Build the calls and run the batch on a temp copy of the profile, as recording.md's Trial run shows.
2. Show its one diff, say how much evidence each new trait rests on, and ask whether to write them.
3. Only after a yes, run the same calls on `.prose/voice.md`. Drop or reword the lines the user turns down; a reworded line gets a fresh trial. Never write a line the user has not confirmed: no script can remove it, and prose obeys it in every later job.

Done when: every line written was shown in a trial diff and confirmed.

## Applying text to a file

1. Show the change as a diff of the project file, and ask for a yes for that file.
2. Search the project for the old string and its key, and list the copies the change leaves out of sync: the key in other locale files, tests and snapshots asserting the old string, docs quoting it. Change each only on its own yes. Never translate into another locale unasked.

Done when: the file holds the approved text and every related copy is changed on a yes or listed for the user.

## When a step goes wrong

- voice.py exit 1, `Record` does not match the evidence lines (a hand edit): show stderr, propose the corrected `Record:` line, edit that line only on the user's yes, and run the call again.
- voice.py exit 1, malformed or duplicated section: show what stderr names and ask the user to fix it by hand.
- `allow` exit 2, unknown rule id: copy the id exactly as the scanner printed it. Any other exit 2: correct the call from the usage line once, then show the error.
- find_copy.py misses a file the user expects: classification goes by path and extension; run `extract` on it, or read it directly.
- `python3` is missing: say so, walk the catalogue's literal triggers by hand, and record nothing.

## NEVER

- **NEVER create or edit AGENTS.md, CLAUDE.md, a rules file or any other instruction file to point at the profile**
  **Instead:** tell the user that prose reads `.prose/voice.md` on its own; if they want other tools to see it, the pointer is theirs to add.
  **Why:** it changes how every agent behaves in the user's repo, unasked, and its copy of the preferences drifts from the profile.

- **NEVER edit a project file because the user picked or blended a variant**
  **Instead:** show the diff, ask for that file, and list the related copies. In UI mode, only `apply` after an `approve` of that proposal writes.
  **Why:** a pick chooses the wording; it does not approve the edit, the file, or the test and locale files the edit would break.

- **NEVER write `.prose/voice.md` with an editor or a shell redirect**
  **Instead:** make every change through voice.py (in UI mode, `voice-write` after a full `record` yes); the confirmed `Record:` fix is the only hand edit.
  **Why:** voice.py keeps the format prose parses and the Record counts; a hand-written range or glob hides which line a decision came from, and an invented placeholder breaks parsing.
