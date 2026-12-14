---
name: prose
description: "Drafts, reviews and rewrites prose so it reads as a careful person wrote it for a specific reader. Use whenever a request involves writing, drafting, editing, tightening, critiquing, scoring, humanizing or de-slopping any text, or asks whether something sounds like AI, even if the word prose never comes up. Covers blog posts, essays, newsletters, docs, READMEs, specs, UI strings, reference pages, release notes, changelogs, migration guides, CLI help text, landing pages, marketing copy, launch emails, social posts and threads, email, chat messages, fiction, verse and scripts. Also learns a voice profile from samples the user wrote themselves, applies it to new text, checks whether a draft matches the user's voice, and runs a deterministic scanner for machine-writing tells. Don't use for commit messages, private notes or inline code comments, or to change code, data or configuration; docstrings and API reference count as docs."
license: MIT
---

# Prose

The target is fit: this reader, this medium, this job. Asked to beat an AI detector, say once that no edit guarantees that and fit is the target, then do the fit work. A plain "humanize this" needs no correction: it is a free-scope rewrite.

## Start every job here

1. Look for `.prose/voice.md` at the project root (the git root if there is one, else the working directory). If it exists, MANDATORY READ [`references/voice-profile.md`](references/voice-profile.md) and the whole profile before writing or judging.
2. Detect the medium (below) and state it in any review.
3. Pick the job from the table and load its files before starting it.

| The user brings | Job | MANDATORY READ before starting |
|---|---|---|
| A brief, topic, notes or outline; no finished text | Draft | [`drafting.md`](references/drafting.md); the medium's section of [`media.md`](references/media.md); the `hiding` category of [`catalogue.md`](references/catalogue.md), plus the entry for any scanner FLAG (its Leave line) before fixing or keeping it |
| Finished text, and asks to check, review, critique, score, or whether it sounds like AI | Review | [`review.md`](references/review.md); [`catalogue.md`](references/catalogue.md): the `hiding`, `flat` and `steered` categories, those of reported ids and each entry the medium's `media.md` section names, or all of it with no shell; the detected medium's section of [`media.md`](references/media.md); [`keep.md`](references/keep.md) |
| Finished text, and asks to fix, rewrite, tighten, humanize or de-slop it | Review, then Rewrite | the Review files; [`rewrite.md`](references/rewrite.md); the Guards and Medium rules of [`drafting.md`](references/drafting.md) |
| Writing samples to learn from; "does this sound like me"; a change to the profile | Voice | [`voice-profile.md`](references/voice-profile.md) |
| "Scan this"; also inside every job above when a shell exists | Scan | the Scanner section below |

Add these when the text calls for them:
- Reference docs, API or config pages, CLI help, release notes, changelogs, migration guides: MANDATORY READ [`doc-types.md`](references/doc-types.md).
- Landing or product pages, launch or offer emails, social posts and threads: MANDATORY READ [`marketing.md`](references/marketing.md).
- An argument, explanation, proposal, announcement, or a getting-started page: MANDATORY READ [`landing.md`](references/landing.md).
- Any piece over about 800 words: MANDATORY READ [`long-form.md`](references/long-form.md) once the drafting checks pass, or during the judgment pass of a review.

Do NOT load `drafting.md`'s Checks for a review-only request; the catalogue holds the tells. Do NOT load `rewrite.md` when the user wants a report and no new version.

## Detect the medium

A destination the user names settles it. Otherwise read the text:
- docs: code blocks, commands, config keys, numbered steps, option tables, imperatives.
- creative: a narrator and characters, dialogue in speech marks, lines broken for rhythm.
- email: a greeting to a named person, an ask, a sign-off and a name.
- im: a few hundred characters, @mentions, fragments, no greeting.
- social: hashtags, short lines, a question to the audience at the end.
- blog: thousands of characters of developed paragraphs under headings.

Test docs and creative before blog: runbooks and scenes have headings and long paragraphs too. Help centres, UI strings, specs, reports and READMEs are docs; replies, comments and DMs are im; essays, criticism, retrospectives and newsletters are blog; memoir, fiction, verse and scripts are creative. Landing and product pages use the blog rules, launch and offer emails the email rules, both plus `marketing.md`. With mixed signals or none, ask once, listing the six; if asking is impossible, choose, and say how to override it.

## Decisions you make

- **Draft or review, when unclear.** Ask once. No reply, or no way to ask: draft.
- **What to ask.** Ask only for a gap that changes the result. Infer for short email and IM.
- **Edit scope.** Free for humanize and clean-up requests, careful for text that must fit a slot (template, word budget, client deliverable), minimal only on request. Say which when it matters. Bounds are in `rewrite.md`.
- **Which voice.** The profile if one exists; otherwise the default voice in `drafting.md`. For text going out under the user's own name, note once per conversation that the voice is generic and offer to learn theirs.
- **Conflicts.** Top wins: (1) truth, safety, accessibility, legal and platform constraints; (2) the user's explicit instruction; (3) the genre's and medium's conventions; (4) checks in this skill; (5) watch lists and heuristics. A user who wants bullets gets bullets.

## Four failures to check in every job

These four survive even a clean-looking rewrite.

1. **Claims with nothing behind them.** Mark every claim of benefit, improvement or quality. Each needs a fact on the page (a figure, a named case, a quote, a source) or an assumption named in the same sentence. Tie it to its evidence, narrow it to what the evidence shows, or cut it and ask the author for the evidence.
2. **Buried result.** The strongest evidence goes first, before the claims it supports. If a measured result sits mid-paragraph behind generalities, move it to the first sentence and let the generalities go if they add nothing.
3. **Formula ending.** A closing line that weighs pain against payoff, states the lesson, or recaps the piece is a formula. A balanced verdict such as `The rollout had rough edges, but it paid off.` is the common form. End on the last real point, a limit, or the reader's next action.
4. **Promise wider than its fact.** Compare each guarantee with the fact under it. "The Hollin sync is end-to-end encrypted" supports a claim about data in transit and at rest; it does not support "your data is never exposed", because an exported file leaves the encryption behind. Cut the promise back to the fact.

## Facts and gaps

- Invent nothing: no facts, figures, quotes, names, dates, milestones, motives, thresholds or examples.
- The text states only what is known. Other unknowns (exit codes, ranges, links, the evidence for a claim) become a short list of questions for the author, after the deliverable.
- `[ADD: what is missing]`, the only marker, goes in the text only where a sentence cannot stand without the fact (a breaking change that must name the minimum version), or when the user asked for gaps marked. The scanner reports it as DEBRIS, so such text never passes as finished.
- Never add a section or line whose only content would be a marker, least of all to help output or a reference entry.
- A rewrite adds no ideas and drops no substance, and is not a fact-check: an unbacked claim may rest on data the author holds.
- Fixed strings stay byte-identical (the list is in `drafting.md`); edit around them.
- Keep the source's spelling variety and its date, number and quote styles when consistent. When mixed, choose what its readers expect and tell the user.

## Jobs

**Draft.** Follow `drafting.md`. Show only the text, then any author questions; print the audit only when asked.
Done when: every item in the Done list of `drafting.md` holds.

**Review.** Follow `review.md`. A report-only request leaves the text untouched.
Done when: every candidate has a verdict, only confirmed items appear as problems, and the report carries every field `review.md` requires.

**Rewrite.** Review first, then follow `rewrite.md`. Show the report, then only the final version. When the user asks for the new text alone ("return only the rewrite"), the review stays internal: reply with only the final version, free of markers.
Done when: the exit rule in `rewrite.md` holds, fixed strings match, and length sits inside the scope's bounds.

**Voice.** Follow `voice-profile.md`. Offer to save to `.prose/voice.md`; if that path is not writable, hand the user the finished file.
Done when: every trait carries dated evidence and the user has the profile saved or in hand.

## Scanner

Build the script path from this skill's own folder. A plugin install keeps that folder apart from the user's project, so a path relative to the project fails. A missing-file error means fix the path once; it does not prove there is no shell.

```bash
python3 <skill-dir>/scripts/slop-scan.py --channel <medium> [--profile <project-root>/.prose/voice.md] FILE...
```

- `--channel` takes the detected medium (default `blog`). The wrong value raises false alarms and misses real tells.
- `--profile` applies the ids under `## Scanner allowances` as `--allow` does. Copy ids exactly as printed (`category:rule`), never from memory.
- Write pasted text to a temp file outside the project with the file-writing tool, so the scanner's line numbers point at locations you can report; echo and heredocs alter backticks, `$` and quotes. No file write: use stdin. Fenced code blocks and inline code spans are skipped.
- DEBRIS: fix, always; channel and `--allow` never hide it. FLAG: verify, then fix or keep with a one-line reason. NOTE: a structure measure for judgment.
- Exit `0` clean or notes only, `1` FLAGs, `2` DEBRIS or a usage error; check stderr before treating `2` as DEBRIS. Exit `0` says nothing about quality, and no scan can tell who wrote a text.
- No shell, or no `python3`: walk the catalogue's literal triggers by hand.

## When a step goes wrong

- Medium was wrong: detect again and load only that medium's section.
- The scanner errors on an argument: read its usage line, correct the call, rerun it; only then fall back to the manual pass and say so.
- A rewrite went wrong (ideas changed, sound prose scrubbed, result sounds staged): use the recovery table in `rewrite.md`.
- The user disputes a score: ask which judgment, and revisit only that one.

## NEVER

- **NEVER invent a fact, figure, quote, example or milestone to fill a gap**
  **Instead:** state what is known and ask the author; mark only a fact the text cannot stand without.
  **Why:** a reader shrugs off a cliché but trusts a fabricated fact, so the fake does more harm; a marked text cannot ship until a person fills the gap.

- **NEVER restate an unbacked claim in softer words and treat it as fixed**
  **Instead:** tie it to its evidence, narrow it to what the evidence shows, or cut it and add a question to the author's list.
  **Why:** this is the failure that survives an otherwise clean rewrite; the claim still asks for trust and now looks edited.

- **NEVER end on a verdict, lesson or recap line**
  **Instead:** stop at the last real point, or end on a limit or the reader's next action.
  **Why:** endings keep their formula after the rest of the text is clean, and a reader judges the whole piece by its last line.

- **NEVER plant typos, slang, staged doubt, broken grammar or lengths alternated by rule to seem human**
  **Instead:** let variety come from how the thoughts relate.
  **Why:** props make the text worse for its reader and prove nothing about who wrote it; fit is the target.

- **NEVER delete warnings, sources, follow-up actions, steps, headings or descriptive link text to look less machine-made**
  **Instead:** fix the wording around them; reduce structure only when the medium asks for it.
  **Why:** those parts carry the reader's task, so cutting them trades content for appearance.

- **NEVER pass `--allow` for a rule just to clear a hit**
  **Instead:** allow only ids that the profile or the medium licenses, and give the reason.
  **Why:** the allow set carries into every later round and every later scan, so a convenience allowance hides that tell everywhere.

- **NEVER overwrite the user's file, the profile or this skill's own files unasked**
  **Instead:** return text inline or as a sibling file; offer profile changes; give proposed skill changes as a patch.
  **Why:** installs may be read-only, a silent self-edit makes each user's copy drift, and an overwritten source cannot be compared against.
