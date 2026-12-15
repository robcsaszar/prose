# Rewrite

Edit scopes, the moves a rewrite may make, the scan-fix-rescan loop and its exit rule, and what to do when a rewrite goes wrong. Start from the confirmed findings of the review; dismissed candidates stay as they are.

Contents: [Scope](#scope) · [Every scope](#every-scope) · [Facts first](#facts-first) · [Rhythm moves](#rhythm-moves) · [Whole-text moves](#whole-text-moves) · [Re-check loop](#re-check-loop) · [Recovery](#recovery) · [Own tics](#own-tics) · [Changes to this skill](#changes-to-this-skill) · [Done](#done)

## Scope

If the user named none, pick one and, where it matters, say which.

- **Free.** The default for humanize and clean-up requests. Cut empty phrases outright; do not reword them. A big drop in length is a correct result.
- **Careful.** For text that must fit a slot: a client deliverable, a fixed template, a word budget. The structure survives, and the length lands between 80 and 110 percent of the original.
- **Minimal.** Only on request. Change only constructions that are clearly machine habits; leave anything arguable.

## Every scope

- Arguments and facts survive; only the delivery changes.
- Each confirmed finding is fixed or removed.
- Missing material and unbacked claims follow SKILL.md's Facts and gaps section and its first and fourth failures.
- The guards in `drafting.md` hold: fixed strings, conventions, structure, no props.
- Keep everything `keep.md` lists as a person's traits, and inject nothing it forbids.

## Facts first

A clean-looking rewrite most often fails here: the vocabulary is fixed, but the unbacked claims stay in milder form, the measured result stays buried, and the verdict ending survives. Before any other move:

1. Find the hardest fact in the source (a measured result, a count, a named case). Put it in the first sentence or the first paragraph.
2. For each claim of benefit or quality, find the fact on the page that supports it. Attach the claim to that fact, narrow the claim to what the fact shows, or cut it, and add a question to the author's list after the rewrite. Not a gentler wording, and not a marker in the text unless the user asked for a draft with gaps marked.
3. Delete a closing line that weighs cost against payoff or states the lesson. If the source names its difficulties only in passing, either state them concretely from the source or drop the reference; do not keep a verdict about difficulties the reader never saw.

> Source: "Moving Larkfield's docs to the new generator was hard but transformative. Contributors collaborate more easily and pages are more consistent. Build time went from 6 minutes to 40 seconds." Rewrite: `Larkfield's docs now build in 40 seconds, down from 6 minutes, since the move to the new generator.` The collaboration claim has no fact behind it, so it goes, and the author's list gets `Do you have evidence contributors collaborate more easily, such as review turnaround before and after?` "Hard but transformative" goes; the source never says what was hard.

## Rhythm moves

Use one only where a confirmed finding calls for it.
- Vary sentence lengths.
- Vary paragraph sizes.
- Swap a stock opening for a specific one: a case, a number, a claim someone could dispute.
- Swap a recap ending for something not yet said (a limit, an action, a principle, a question left open) or simply stop at the last real point.

Medium exceptions; keep them exactly:
- **Docs:** none of the four. Procedures are followable because their shape is even, and a spec that signs off with a provocation is broken. Everything else in this file applies.
- **Creative:** the ending move flips. A final line that spells out the meaning is itself the tell, so delete it; do not substitute a lesson or a dare. Sentence and paragraph rhythm belong to the author.
- **Email and IM:** openings and closings follow the medium rules in `drafting.md`, not the opening and ending moves here.

## Whole-text moves

Use these after the line edits, when the piece still has a machine silhouette.

- An opening that turns the title into a dictionary definition, then widens into a stock scene-setter: begin where the thinking begins. If a definition is needed, give it in one flat sentence.
- A paragraph whose last sentence restates what the paragraph showed: delete that sentence. Across a whole piece this alone cuts deep, and under free scope that is the intent.
- A study or percentage the source never contained: replace it with a sentence that admits the gap. A post for a fictional sleep app that cites `a recent study` with an exact figure and no name becomes a plain statement of what the app measures, plus a question to the author about the study.
- Paragraphs all built on one internal sequence (claim, reason, consequence): break the mould at least twice. One paragraph opens on a case, one runs long, one is two sentences. The order follows the argument.
- An ending that lists the points back: remove it; finish on something new, or stop.
- A piece that never meets an objection: if serious critics exist, give their best point a sentence or two, then rebut or concede. Never invent a critic.
- A source with no facts at all: deliver a shorter text and a list of what is missing (a study, a case, a timeframe, an opposing view). Never a longer, more convincing fake.

## Re-check loop

At most three rounds.

1. Rewrite from the confirmed findings and the rules in this file.
2. Scan again with the same channel and the same allowances. Fix DEBRIS other than intended gap markers at once. Fix each new FLAG, or keep it with a one-line reason.
3. Cross-examine: take the other side and argue the new version is still machine-made. Press hardest on what clean-up itself leaves behind: certainty flat across the text; every paragraph ending on a quotable line; a two-sentence negation that denies one thing and crowns another; not one ordinary sentence; confessions that cost nothing; invented suspense filling the hole the removed hooks left; claims still standing with nothing under them. Give one line of evidence per charge.
4. If a charge sticks, fix it and return to step 2. If none sticks, or the third round is done, stop.

Exit when: no DEBRIS remains except intended gap markers, each listed for the user; every FLAG still present has a one-line reason (a medium norm or a profile entry); the cross-examination cannot point to a cluster. List the accepted exceptions. Show only the final version, after the report, or alone when the user asked for the text alone; no intermediate drafts.

The loop exists because a model checking its own output against written instructions rarely sees whole-document shape problems. A deterministic scan that feeds exact locations into the next round is what removes them.

DEBRIS inside a fixed string (a code sample, a quoted chat log, a test string) stays. Report it as an accepted exception; the exit rule treats it as one.

## Recovery

| Symptom | Action |
|---|---|
| Medium was wrong | Detect again, docs and creative before blog; load only that medium's section. |
| The ideas changed | Restore the substance; keep only delivery edits. |
| Sound prose got scrubbed | Run the defence pass from `review.md` on your own edits; whatever it would dismiss goes back. |
| It sounds staged, not clean | One staging device in the whole piece, no more. |
| An author's legitimate phrase keeps firing | Propose it for the profile's `## Scanner allowances`; pass its id on every later run. |
| The user disputes a score | Ask which judgment; revisit only that one. |

## Own tics

A substitute phrase you have reached for in three or more separate texts is a tell. Retire it. The cure is to open on the substance, not to coin a fresher substitute.

## Changes to this skill

Do this on the user's request alone. Output proposed additions as a patch; never edit the installed files. Each proposal is concrete enough to illustrate, names its catalogue key, and repeats no existing entry. A literal, mechanical tell may come with a proposed scanner rule and a test fixture, and must leave the clean fixtures silent.

## Done

- The loop's exit rule holds.
- Every fixed string matches the source.
- The source's conventions are kept.
- Length sits inside the scope's bounds: careful scope between 80 and 110 percent; free scope may be much shorter.
