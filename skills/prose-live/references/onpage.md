# On the page

The agent's side of UI mode: each event `take` returns, the command that answers it, and what each refusal means. Loaded before the first onpage.py command of a session.

## Contents

- [Commands and exit codes](#commands-and-exit-codes)
- [Opening and resuming](#opening-and-resuming)
- [The event loop](#the-event-loop)
- [Event table](#event-table)
- [Benches: ask, refine, blend](#benches-ask-refine-blend)
- [Outcomes](#outcomes)
- [Locate](#locate)
- [Proposals and writes](#proposals-and-writes)
- [Voice from the page](#voice-from-the-page)
- [Scan hits from the page](#scan-hits-from-the-page)
- [What the page shows](#what-the-page-shows)
- [Ending](#ending)
- [When something looks wrong](#when-something-looks-wrong)
- [Limits to tell the user](#limits-to-tell-the-user)
- [Worked example](#worked-example)

## Commands and exit codes

Every command is `python3 <skill-dir>/scripts/onpage.py COMMAND`, run from the project root. It prints one JSON object on stdout, whose `then` list holds the commands that usually follow, skill path filled in.

Text that reaches the page, above all `say --text`, goes through a quoted heredoc or `$'…'`, so quotes and backslashes arrive as written. Inside double quotes the shell can leave stray backslashes on the page:

```bash
python3 <skill-dir>/scripts/onpage.py say --text "$(cat <<'EOF'
The "Plainer" row drops "your"; the catalogue key stays signup.heading.
EOF
)"
python3 <skill-dir>/scripts/onpage.py say --text $'Kept the row\'s full stop, as you asked.'
``` A failure prints `{"error": CODE, "message": ...}` on stderr, sometimes with more fields (`candidates`, `reasons`, `row`, `rule`, `stderr`).

| Exit | Meaning | What to do |
|---|---|---|
| 0 | Success, including `take` returning `quiet` or `closed` and `locate` finding nothing | Read `status` where the output has one |
| 1 | Refused: a rule or a missing yes stopped it, and nothing was written | Act on the `error` code as the sections below say |
| 2 | Usage error: unknown flag, bad value, unreadable or non-JSON input | Correct the call from the message once, then show the error |
| 3 | No session, or the server is not answering | Run `open` again with the same target; the server restarts and its log replays |
| 4 | Internal error | Show the message; `trail` and `.prose/ui/server.log` hold the detail |

## Opening and resuming

`open (--url URL | --static PATH) [--port N] [--narrow PX] [--no-narrow] [--medium docs|blog|email] [--no-browser]`

- `--url` names a dev server on this machine (`localhost`, `127.0.0.1`, `[::1]`), over `http` or `https`. `--static` takes an `.html` file or a folder inside the project.
- `--narrow` sets the phone width for fit checks, 320 to 480, default 375. `--no-narrow` turns off the hidden frame that measures at that width.
- `--medium` sets the medium for page scans until the user changes it in the Page tab; default `docs`.
- The output carries `url` (the browser opens it unless `--no-browser`; give it to the user too), `resumed`, `gitignore_advice` and `profile` (`exists`, `problems`). Show profile problems before the first bench, as SKILL.md's start steps say. `.prose/ui/` holds tokens and page text, so it must stay out of version control; add it to `.gitignore` on the user's yes.

| Refusal | Meaning | What to do |
|---|---|---|
| `prose_missing` | the prose skill is not beside this one | Stop, as SKILL.md's start steps say |
| `upstream_not_loopback` | the URL points off this machine | Ask for the local dev server URL |
| `upstream_unreachable` | nothing answers at the URL | Ask the user to start the dev server, then `open` again |
| `static_outside_project` | the path is outside the project root | Serve a folder inside the project |
| `session_running` | a session in the other mode, or on another static folder, is running | `close`, then `open` |
| `port_in_use` | the `--port` given is busy | Leave `--port` out |
| `server_boot_failed` (exit 3) | the server did not start within 5 seconds | Show the `log` lines it prints |

**Resuming.** One session runs per project. When the session's server is still running, `open` prints `"resumed": true` and changes nothing, except that a different `--url` points the proxy at the new URL. When the server has stopped, `open` starts a new one for the same session, and the log replays its picks, benches, proposals and the `take` cursor. Open tabs then show "Prose restarted. Reload to reconnect", and what the user typed comes back after the reload. The server stops on its own after 8 hours without a request; `open` resumes it.

**Presence.** The pill reads Listening while a `take` is open, Working for up to 10 minutes after one returned an event, and Away after that, or 2 minutes after a `quiet` with no new `take`. While the agent is away, the page accepts requests, holds them, and tells the user to resume prose-live in chat. In a new turn, run `open` with the same target, then `info` for the open picks, proposals and trials and the suggested `next` command, then `take`.

## The event loop

`take [--wait SECONDS]` waits up to `--wait` seconds (1 to 280, default 90) for the next thing the user does. Run it in the foreground with a shell timeout longer than the wait; a `take` in the background leaves nobody to answer. It prints one of three things:

- `{"status": "event", "event": {...}, "repeat": ..., "pending": N, "browsers": N}`: answer the event, then take again. `pending` counts the events queued behind it.
- `{"status": "quiet", "browsers": N, ...}`: nothing happened; take again. If `browsers` stays at 0, ask whether the page is open.
- `{"status": "closed", "reason": ...}`: the session ended; run `close`.

**Ending the turn.** After 3 `quiet` results in a row, with every event taken answered, stop taking. Tell the user that the session stays open, that the page holds what they do meanwhile, and that a message in chat resumes it; if `browsers` read 0 each time, ask in the same message whether the page is still open. Then end the turn. The server keeps running between turns, and only `close` stops it. In the later turn, run `open` with the same target, then `info`, then `take`, as Presence says.

Every event carries `type`, `seq` and `at`. Two fields change the answer:

- `"repeat": true` means an earlier `take` printed this event and may have died before you acted. Check the phase of its pick, proposal or trial in `info`, and skip what is already done.
- `"moot": REASON` marks an event that has lost its point, such as a `refine` for a pick the user cancelled. Skip it and take again.

The page lets one pick wait for options at a time. A second ask is refused until the first has its bench or its `say --problem`, unless the user replaces it.

## Event table

| Event | The user | Answer with |
|---|---|---|
| `ask` | asked for options (`mode: bench`, `count` 3 or 4) or one rewrite (`mode: rewrite`) | `bench`, or `say --problem` when it cannot be met |
| `refine` | asked to change one row (`variant`, `prompt`) | `bench` with that row alone and its `n`, or `say --problem` |
| `outcome` | chose a row, kept the current text, edited a row, blended or rejected all | nothing that writes; see Outcomes for `blend` and `reject` |
| `use` | pressed Put this in the source, Propose this too, or Revert | `propose` |
| `place` | chose one of the places `propose` listed | `propose` again with the same variant or text |
| `approve` | pressed Write to file | `apply --proposal XID` |
| `decline` | pressed Not now | nothing; the pick stays open |
| `verified` | had the page report what it shows after a write | a line in chat |
| `teach` | asked to teach the voice from a pick's outcome | `voice-trial` |
| `record` | pressed Write these lines, or left items out first (`drop` holds their numbers) | `voice-write`, or `voice-trial --rebuild TID` |
| `discard-trial` | discarded a trial, or left out every item (Write nothing) | nothing; the trial is closed |
| `margin` | gave a verdict on a scan hit | see Scan hits from the page |
| `samples` | sent blocks from the page as writing samples | `voice.py measure`, then `candidates` |
| `candidates` | confirmed, edited or dropped candidates | `voice-trial` with the confirmed and edited ones |
| `trait` | questioned a recorded trait ("Doesn't fit me") | `say` with the choices in Voice from the page |
| `cancel` | dropped a waiting pick | nothing |
| `end` | pressed End session | `close` |

## Benches: ask, refine, blend

An `ask` carries the whole `pick`:

- `text`: the visible text, whitespace collapsed. Inline elements become numbered tokens such as `⟦1⟧terms⟦/1⟧`; a line break or image inside the block becomes `⟦2/⟧`.
- `selection`: null for a whole block, or `{start, end}` offsets into `text` when the user picked part of it. Bench only the selection.
- `target`: `text`, or the attribute the user chose instead (`aria-label`, `title`, `alt`, `placeholder`).
- `element`, `neighbors` (nearby text blocks), `page` (`url`, `title`, `lang`) and `fit` (measurements of the current text).
- `place`: the locate result, when the page asked for one. Take the kind and medium from its top candidate, as Variant bench step 1 does. With no `place`, run `locate --pick ID`.

The `prompt` steers the directions (`Shorter`, `Warmer`, or the user's own words). Build the rows as Variant bench steps 2 and 3 and bench.md say. Skip step 4's temp file: `bench` runs slop-scan.py on the rows and refuses any row that step would rework. Row 0, the current text, is added by the page.

Pass the rows as JSON on stdin:

```bash
python3 <skill-dir>/scripts/onpage.py bench --pick p1 --variants - <<'EOF'
{"rows": [
  {"name": "Shorter", "text": "Create account", "changed": "two words; dropped \"your\""},
  {"name": "Plainer", "text": "Set up your account", "changed": "plainer verb"},
  {"name": "Full stop", "text": "Create your account.", "changed": "closing full stop"}
]}
EOF
```

- `name`: 1 to 4 words, at most 32 characters, unique in the bench.
- `text`: the variant, with every token of the current text in the same order.
- `changed`: the what-changed line.
- `flags_kept` (optional): rule ids of FLAGs the row keeps on purpose, because the rule is the axis under test or its Leave line applies. Name each one in `changed` too.
- `medium` (optional, beside `rows`): defaults to the medium of the kind in the pick's `place`, else the session's. `bench` does not see a `locate` you ran yourself, so after `locate --pick`, set `medium` from the chosen candidate's `kind`: ui and docs give `docs`, marketing gives `blog`, email gives `email`.

`mode: rewrite` takes one row in the direction of the prompt; `mode: bench` takes `count` rows. For a `refine`, send one row with `n` set to that row's number; the other rows stay as they are.

| Refusal | Meaning | Fix |
|---|---|---|
| `phase` | the pick is not waiting for a bench: already answered, cancelled, or never asked | Check `info`; a repeated event may already have its bench |
| `count` | the wrong number of rows, or a refine without exactly one row and its `n` | Send the number the pick asked for |
| `name` | a name is empty, too long or used twice | Rename the direction |
| `rejected_direction` | a name matches a direction under `## Rejected directions` | Choose another axis |
| `duplicate` | a row is empty, over 4,000 characters, or equal to the current text or another row | Write a different variant |
| `fixed_strings` | a row loses, adds or reorders a placeholder, ICU block, tag, entity or token; `missing` and `extra` list them | Restore them byte for byte |
| `debris` | a row has DEBRIS (`row`, `rule`) | Rework that row |
| `unnamed_flag` | a row has a FLAG missing from its `flags_kept` | Rework it, or keep it under the bench rules and list it |
| `flag_not_named` | a kept rule is missing from the row's `changed` | Name it there |
| `scan_failed` | the scanner refused the rows | Show the scanner's message, which the refusal quotes |

When a request cannot be met, end the wait with `say --pick ID --problem --text MSG` (at most 500 characters). The page puts the user's prompt back in the box. Cases:

- The prompt names a rejected direction. Say when it was rejected and ask whether to try it anyway; bench it only after a yes in chat or a fresh ask.
- A direction needs inline elements added, removed or reordered. That is a code change; say so.
- The fixed strings or the facts rule out the change asked for.

Fit results arrive with the outcome. Leave the rows as they are when a fit badge fails; the user saw the badge, and `propose` repeats a failure of the chosen row as a warning.

## Outcomes

An `outcome` is evidence. It writes nothing and needs no command, with two exceptions:

- `choice: blend`, with `instruction`: write the blended text and `bench` it as one row with no `n`. It is numbered after the existing rows, and the user chooses it like any other.
- `choice: reject`, with `reason`: record nothing yet. Run a `reject-direction` call for the direction the user names through `voice-trial`, where the Voice tab asks for the yes, and `say` that Show options gives a fresh bench that avoids it. When the reason names no direction, `say` which direction each row pushed and ask which ones missed.

`choice: edited` carries the user's `text`; it becomes a `correction` line if the user teaches from it. A later `teach` names only the pick, so build its calls from this outcome; `trail` shows it again if needed.

## Locate

`locate --pick ID [--all]`, or `locate --text TEXT [--near TEXT]... [--url URL] [--lang LANG] [--all]`, is read-only. It prints `status`, up to 12 `candidates` (`--all` lists every one), and `reasons` when nothing matched. Each candidate has `file`, `line`, `col`, `kind` (a find_copy kind, or `code` for a string literal in source), `format`, `key` (dotted path or msgid, else null), `source_text`, `match` (`exact`, `template`, `substring`, `literal`), `score`, `evidence` and `generated`.

- **found**: one candidate, or one far ahead of the rest. `propose` uses it without `--at`.
- **ambiguous**: the text is in several places. Read the code around each candidate, and choose one only on evidence from the pick: its neighbours, the URL, the element's attributes, or the component that renders a key. Then propose with `--at FILE:LINE --why "chosen over 2 others because ..."`; the reason shows on the diff as a warning. Without such evidence, the user chooses: `propose` has put the chooser on the page, and a `place` event follows. The same text in places that render separately, such as "Cancel" in many dialogs, stays unchanged everywhere but the chosen place; the others show as related.
- **not_found**: `reasons` says why: `looks like data`, `partly matches FILE:LINE; the rest is built at runtime`, `only in generated files`, `no catalogue for lang`, or `not in tracked source (may come from a CMS, an API or a package)`. Read the code to find where the text is put together. If one source place holds it, propose with `--at`, adding `--patch` when the built-in edit cannot express the change. If it comes from data, a CMS, an API or a package, `say` so and give the chosen wording for the user to copy.

## Proposals and writes

`propose --pick ID (--variant N | --text NEW | --related RID | --revert XID) [--at FILE:LINE] [--patch FILE] [--why TEXT]` answers a `use` event with the field it carries: `variant` gives `--variant N`, `text` gives `--text NEW`, `related` gives `--related RID`, and `revert` gives `--revert XID`.

It prints `proposal` (`x1`, `x2` and so on), `file`, `line`, `diff`, `digest`, `warnings` and `related`, and shows the diff card on the page. Tell the user in chat which file it touches and any warning, then take: the user answers with `approve` or `decline`. Warnings cover other uncommitted changes in the file, other places the key renders, a place the agent chose (`--why`), a fit failure of the chosen row, and a catalogue in another language than the page's.

**Related copies.** Each item has `id` (such as `x1.r2`), `kind`, `file`, `line`, `snippet` and `action`. With `action: propose`, the page offers Propose this too, which returns as a `use` with `related`; each becomes its own proposal with its own yes. Items with `action: none` are only listed: other languages (never translated unasked), the same text elsewhere, and other places a key renders.

**Related, read-only.** `related --at FILE:LINE [--text OLD]` lists the copies an edit at that line would leave out of sync, as `items` with the fields above, and `beyond`, the count past the cap of 50. Its ids (`r1`, `r2`) belong to no proposal, so `propose --related` does not take them. It also prints the `key` at that line and the `text` it searched for. Run it after `locate --text` to see what else holds the string. `--text` names the old string when none starts at that line, or when the one that does is not the one you mean.

**Fallbacks.** `--at FILE:LINE` places the edit when locate could not; the picked text must be in the string at that line. `--patch FILE` takes a unified diff you wrote for a place the built-in edit cannot handle. It must change one file, stay within 30 lines of the located line, and remove text that contains the old text. The user sees and approves it like any other proposal.

| Refusal | Meaning | What to do |
|---|---|---|
| `ambiguous` | several candidates, listed in `candidates`; the chooser is on the page | Propose with `--at` on evidence, or take and wait for `place` |
| `not_found` | no candidate; `reasons` says why | As Locate says |
| `not_at_location` | the picked text is not in the string at `--at` | Check the line |
| `structure_mismatch` | the new text changes inline elements | Write a `--patch`, or `say` it is a code change |
| `patch_out_of_bounds` | the patch changes more than one file, reaches past 30 lines, or does not remove the old text | Narrow the patch |
| `fixed_strings` | the new text changes placeholders, tags or tokens | Restore them |
| `bad_text` | the new text is empty or over 4,000 characters | Send the row's text |
| `duplicate` | the new text equals the text in the source, as after an `edited` outcome that changed nothing | Nothing to propose; tell the user the source already says it |
| `stale` (with `--revert`) | the written text is no longer in the file | Read the file; if the old text still belongs there, propose it with `--text` and `--at` |
| `generated` | the file is git-ignored, in a build folder, or marked as generated | Propose in the file it is generated from |
| `not_utf8`, `unreadable` | the file is not UTF-8 or cannot be read | Give the user the wording to change by hand |
| `instruction_file`, `profile_file`, `outside_project` | an agent instruction file, anything under `.prose/`, or a path outside the project | Leave it; tell the user where the text lives |
| `not_proposable` | that related item is only listed | Tell the user it stays as it is |
| `phase` | no such pick, row or related item, or a revert of something never written | Check `info` |

`apply --proposal XID` answers `approve`. It writes only when the log holds the user's yes for that exact diff and the file still matches it. It prints `expect`, the text the page should now show, and the page checks for it.

| Refusal | Meaning | What to do |
|---|---|---|
| `no_approval` | no yes yet, or the yes was for another diff | Wait for `approve` |
| `phase` | the proposal was declined, already written, or does not exist | Check `info` |
| `stale` | the file changed after the proposal | Propose again; the user approves the new diff |

After `apply`, take until the `verified` event for that proposal:

- `shown: true`: the page shows the new text (`how` is `hot-reload` or `reload`). Report the file and line in chat.
- `shown: false`, with `seen`: the edit went to a place that does not render here, such as another candidate, a cached build, or a catalogue the dev server reads only at start. Say which, and offer the fix: restart the dev server, choose another candidate, or Revert.
- `how: later`, `reason: not on screen`: the text lives in a dialog, toast or other state. The page keeps watching and sends a second `verified` when the text appears.

## Voice from the page

recording.md governs every call. The page changes two things: where the trial diff shows, and how the yes arrives.

`voice-trial --calls FILE|- [--pick ID]` (or `voice-trial --rebuild TID`, below) takes a JSON array of voice.py argument lists. Each list starts with `add-evidence`, `allow`, `reject-direction`, `instruct` or `samples`, and leaves out `--file` and `--dry-run`, which onpage.py sets:

```json
[["add-evidence", "--trait", "Plain verbs in headings", "--kind", "pick", "--applies-to", "docs",
  "--what", "chose 'Set up your account' over 'Create account'", "--where", "locales/en.json:12"]]
```

It runs the calls on a copy of the profile and prints `trial` (`t1`, `t2` and so on), `diff`, `digest` and `items`, one per call in the order given. Each item has `n` (1, 2 and so on), `call` (the voice.py command), `summary` (plain words, such as `Evidence for "Plain verbs in headings": chose …`), `lines` (the profile lines the call adds, each with a plain-words `note`) and `removed` (lines it replaces, such as an old `Record:` count). The Voice tab shows each item with its lines and one "Leave this out" box. The user keeps or leaves out whole items, never single lines, so whatever is kept is a set of calls voice.py can write. Give each piece of evidence, allowance, rejected direction and instruction its own call, so the user can leave out one without the others. When a choice contradicts a settled trait, `say` so before the trial, with the narrower-trait option recording.md gives.

| Refusal | Meaning | What to do |
|---|---|---|
| `bad_calls` | not a non-empty array of string lists | Fix the JSON |
| `call_refused` | a call is not one of the five commands, or sets `--file` or `--dry-run` | Remove it |
| `voice_refused` | voice.py refused call number `call`, giving its reason in `stderr`; the trial is discarded | Handle it as SKILL.md's When a step goes wrong says, then run a new trial |

On `record`:

- Empty `drop`: run `voice-write --trial TID`.
- Non-empty `drop`: the numbers are the `n` of the items the user left out. Run `voice-trial --rebuild TID`: it runs the trial's calls without those items, for the same pick, and the Voice tab shows the new trial for a fresh yes. To reword a call instead (the user typed a change), run `voice-trial --calls -` with the batch you want. The old trial writes nothing.
- When the user leaves out every item, the button reads "Write nothing" and the page sends `discard-trial`, not `record`; nothing is written and no rebuild is due.

`--rebuild` refuses with `phase` when the trial was not sent back with items left out, and with `nothing_left` when no call would remain.

`voice-write` runs the same calls on a fresh copy of `.prose/voice.md` and, only when the result equals the trial, puts it in place of the profile in one step, keeping its encoding and line endings. Every refusal leaves the profile as it was:

- `no_approval`: the trial lacks a full yes, or the user left items out (the message names the `--rebuild` to run).
- `voice_refused`: voice.py refused call number `call` on the current profile; handle it as for a trial, then run a new one.
- `diverged`, with a diff: the profile changed under the trial. Show that diff to the user and build a new trial.
- `phase`: the trial is already written.

On success the trial is marked written. A `note` in the output means the lines are in the profile but the page was not told; it shows them after `open` and a reload.

**Teach.** A `teach` event names the pick. Build its calls from that pick's outcome with recording.md's Outcome to calls table, then run `voice-trial --pick ID`.

**Samples.** A `samples` event carries `blocks` (each with `text`, `url` and `place`) and `ai_free: true`, which the page requires. Write the texts to a temp file outside the project and continue at Voice tuner step 2: measure, read, filter, and mark thin candidates. Post them with `candidates --file -`:

```json
{"words": 140, "items": [{"id": "c1", "trait": "Short plain sentences", "applies_to": ["docs"],
  "evidence": ["Keep every note in one place."], "counts": {"sentences": 3}, "strength": "thin"}]}
```

Each item needs `trait`, `applies_to`, `evidence` and `strength` (`solid` or `thin`). For `--where`, use the block's located `file:line`, else `pasted`.

**Candidates.** A `candidates` event carries `items`, each with `id`, `action` (`confirm`, `edit` or `drop`) and, for an edit, `text`. Build one trial from the confirmed and edited ones, plus one `samples` call for the batch.

**Doubts.** A `trait` event (`heading`, `note`) means the user thinks a trait does not fit them. voice.py never deletes, so `say` the three choices: a narrower trait backed by new evidence, or a line against the trait (`--against`), each through a trial; or removing it by hand, with the file and line for the user to edit.

## Scan hits from the page

The Page tab scans the visible text with margin.py and draws each hit in place. A `margin` event carries `hit`, `choice`, `rule`, `severity` and `match`.

| `choice` | What to do |
|---|---|
| `fix` | Nothing yet. The page opens that text in the Text tab with the prompt `Fix SEVERITY RULE`; answer the `ask` that follows with a bench whose rows all clear that rule |
| `keep-once` | Never reaches the agent; the page hides that underline for the session |
| `allow-rule` | The user wants the rule off for all their writing: an `allow` call through `voice-trial` |
| `keep-phrase` | The user keeps one phrase in one kind of text: an `add-evidence --kind pick` call on a trait naming the phrase, with the rule id in `--what`, through `voice-trial` |
| `ask-exception` | The user thinks a DEBRIS hit is quoted on purpose. Read the rule's catalogue Leave line. If it covers the hit, run `say --keep-hit HID --text MSG`, and the server keeps it once with a note that it shows on every scan. If not, `say` that it needs a fix |

DEBRIS takes Fix alone; the server refuses `allow-rule` and `keep-phrase` on it.

## What the page shows

**Working veil.** From the moment the user sends an ask or a refine until a `bench`, a proposal or a `say` reaches the page, a tinted veil with a sweeping sheen covers the picked element. Over a small piece it shows a tray of index cards, one per option asked for, each standing up as its option arrives; when the piece is too small to hold the tray, the tray sits on a plate beside it, wherever it covers the least of the page. A piece wider or taller than 400 px gets one hairline per rendered line of its text instead, drawn in one after another, with the count of arrived options in a chip just outside the veil, clear of the piece's text. Cancel and End session lift it too, and it never takes the user's clicks. To the user, a silent agent looks busy, so end a request that cannot be met with `say --problem` rather than leaving it.

**Hold during a diff.** Once the user has chosen a row and a proposal for that pick waits for an answer, the page keeps showing the chosen text in place of the current one. After Write to file it stays until `apply` lands and the reload, or hot reload, shows the written text; Not now, a cancel or another ask put the current text back. It is a preview only: the file changes at `apply` and nowhere else.

**Voice at a glance.** The Glance tab's Voice view lays out `.prose/voice.md` on one screen, from `GET /__prose/profile`, which takes the page token and the Host check like every page route. It shows the samples and calibrated lines, then one card per trait: its media, a for and against bar, a "settled" mark at 2 or more for with more for than against, and the latest evidence line, as before → after when that line quotes both texts. Phrase `--what` with both quotes, as in `chose "Set up your account" over "Create account"`, so the card can show the pair. Rejected directions, scanner allowances and instructions follow, and parser problems come first. Without a profile, it says that a pick or a teach on the Text tab starts one.

**Type on this page.** The Glance tab's Type view groups the page's visible text by font family, size, weight and line height, largest first. Each row sets a line of the page's own text in that style and lists the elements using it, their tags and the longest rendered line in characters; clicking a row outlines those elements for 2 seconds. It reads the live page when the tab opens and after a write reloads it. None of it reaches the agent: when a measure or a heading size matters to a choice, ask the user to read it from the tab.

## Ending

On `end`, a `closed` status, or the user ending the session in chat, run `close`. It removes the overlay from every tab, stops the server, moves the log to `.prose/ui/history/`, and prints:

- `applied`: each proposal written, with its `file:line` and whether `verified` confirmed it.
- `trials_written`: each trial whose lines are in the profile.
- `trials_not_written`: trials the user said yes to that `voice-write` never wrote. Their lines are not in the profile; say so.
- `abandoned`: proposals and trials left without an answer.
- `server_answered`: false when the server had already stopped, as after its idle limit. The lists then come from the session log, `rebuilt_from_log` is true, and `note` says so. When the log could not be read, `rebuilt_from_log` is false and `note` says the lists may be incomplete; read `trail --session ID` and report from it.

Report every list. Exit 1 with `left` means the server would not stop; give the user its pid.

## When something looks wrong

- `info` prints presence, connected `browsers`, `requests_proxied`, `documents_rewritten`, `overlay_connections`, `csp_rewrites` per directive, `html_not_rewritten` with reasons, the open picks, proposals and trials with their phases, the voice `candidates` last posted, `queue`, `corrupt_lines`, and `next`, the command it suggests.
- A `note` in `info` means pages went out without the overlay connecting: a service worker serving cached pages, a policy with `sandbox`, or a script the proxy could not see. `html_not_rewritten` names pages sent brotli-only or in UTF-16.
- `csp_rewrites` counts what the proxy relaxed in the page's security policy so the overlay could load. Tell the user it happens on the local proxy only, never in their config or headers.
- `trail --tail N` prints the last N log entries, 50 by default; `--session ID` reads an ended session from `history/`.

## Limits to tell the user

Name a limit when the session runs into it:

- The overlay knows only what the page shows. Text in images, canvas, video and frames from another site cannot be picked; dialogs, toasts and error states must be on screen to pick.
- Finding the source is a ranked match. Text built at runtime or taken from a CMS, an API or a package may not be found; the diff and the `verified` check are the safeguards.
- Previews swap text on the page. They show layout as it will be, but not effects that need the app to know the new text, such as a character counter.
- The narrow check loads the page a second time in a hidden frame, which runs the app's code again; `--no-narrow` turns it off.
- Fit is measured in this browser, at this zoom and font set, at one narrow width.
- Some setups read locale files only at start; the change then shows after a dev-server restart.
- Any script in the app can act as the user in the overlay. Use the mode on an app the user trusts, such as their own development build, and close the session on a shared machine.
- One session runs per project, and one pick waits for options at a time. Requests made while the agent is away wait until the user resumes it in chat.

## Worked example

The user picks the signup heading, "Create your account", and asks for 3 options. Outputs are cut to the fields that matter.

```bash
python3 <skill-dir>/scripts/onpage.py take --wait 90
# {"status": "event", "event": {"type": "ask", "pick": {"id": "p1", "text": "Create your account", ...},
#   "mode": "bench", "count": 3, "prompt": ""}}

python3 <skill-dir>/scripts/onpage.py bench --pick p1 --variants - <<'EOF'
{"rows": [{"name": "Shorter", "text": "Create account", "changed": "two words; dropped \"your\""},
          {"name": "Plainer", "text": "Set up your account", "changed": "plainer verb"},
          {"name": "Full stop", "text": "Create your account.", "changed": "closing full stop"}]}
EOF

python3 <skill-dir>/scripts/onpage.py take --wait 90
# outcome: {"choice": "variant", "variant": 2}  (evidence only; nothing to run)
python3 <skill-dir>/scripts/onpage.py take --wait 90
# use: {"pick": "p1", "variant": 2}
python3 <skill-dir>/scripts/onpage.py propose --pick p1 --variant 2
# exit 1, {"error": "ambiguous", "candidates": [locales/en.json:12 key signup.heading,
#   src/components/SignupCard.tsx:12]}; nothing in the pick tells them apart, so the user chooses

python3 <skill-dir>/scripts/onpage.py take --wait 90
# place: {"pick": "p1", "candidate": 0}
python3 <skill-dir>/scripts/onpage.py propose --pick p1 --variant 2
# {"proposal": "x1", "file": "locales/en.json", "line": 12, "related": [locales/de.po:8 msgid,
#   src/components/SignupCard.test.tsx:5, src/components/SignupCard.tsx:12 same text, not changed]}

python3 <skill-dir>/scripts/onpage.py take --wait 90
# approve: {"proposal": "x1", "digest": "bba5..."}
python3 <skill-dir>/scripts/onpage.py apply --proposal x1
python3 <skill-dir>/scripts/onpage.py take --wait 90
# verified: {"proposal": "x1", "shown": true, "how": "hot-reload"}

python3 <skill-dir>/scripts/onpage.py take --wait 90
# teach: {"pick": "p1"}
python3 <skill-dir>/scripts/onpage.py voice-trial --pick p1 --calls - <<'EOF'
[["add-evidence", "--trait", "Plain verbs in headings", "--kind", "pick", "--applies-to", "docs",
  "--what", "chose 'Set up your account' over 'Create account'", "--where", "locales/en.json:12"],
 ["instruct", "--text", "Headings say what the reader does."]]
EOF
# {"trial": "t1", "items": [
#   {"n": 1, "call": "add-evidence", "summary": "Evidence for \"Plain verbs in headings\": chose ...",
#    "lines": ["## Plain verbs in headings", "Applies to: docs", "Record: 1 for, 0 against",
#              "- 2026-12-15 pick: chose ... (locales/en.json:12)"]},
#   {"n": 2, "call": "instruct", "summary": "Instruction: Headings say what the reader does.",
#    "lines": ["- \"Headings say what the reader does.\" (2026-12-15)"]}]}
#   (each line is printed as {"text": ..., "note": ...})
python3 <skill-dir>/scripts/onpage.py take --wait 90
# record: {"trial": "t1", "drop": [2]}  (the user left the instruction out)
python3 <skill-dir>/scripts/onpage.py voice-trial --rebuild t1
# {"trial": "t2", "rebuilt_from": "t1", "items": [{"n": 1, "call": "add-evidence", ...}]}
python3 <skill-dir>/scripts/onpage.py take --wait 90
# record: {"trial": "t2", "drop": []}
python3 <skill-dir>/scripts/onpage.py voice-write --trial t2
```

In chat, the agent reports the write to `locales/en.json:12` and that the page shows it, says that the German catalogue and the test still hold the old text and that each can be proposed from the diff card, and quotes the trait line it recorded. Then it takes again.
