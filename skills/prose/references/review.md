# Review

How to review finished text, how to verify each candidate before calling it a problem, and what the report must let its reader do.

Contents: [Inputs](#inputs) · [Passes](#passes) · [Verify a hit](#verify-a-hit) · [Substance](#substance) · [Report](#report) · [Scores](#scores) · [Done](#done)

## Inputs

The text; the medium (detected, and stated first); the profile, if one exists; what the user wants back (a verdict, a new version, or both). A report-only request leaves the text untouched.

## Passes

The order inside each pass is yours. Three constraints hold: detect before scanning; collect every candidate (scanner and judgment) before verifying any; verify before reporting anything.

1. **Detect the medium.** State it with the signals that decided it, so the user can correct it.
2. **Mechanical pass.** Run the scanner with the detected channel and the profile's allowances. No shell: walk every catalogue category's literal triggers by hand.
3. **Judgment pass.** Read against the catalogue categories SKILL.md routes, plus `media.md` for the detected medium only. Add `doc-types.md`, `marketing.md`, `landing.md` or `long-form.md` when SKILL.md routes to them. Record each candidate with its exact quote and location.
4. **Order of evidence.** Find the strongest piece of evidence in the text (a measured result, a named case, a quote). If it sits after the claims it supports, or mid-paragraph behind generalities, that is a confirmed problem: the reader meets the claims with nothing to weigh them by. Mark every claim of benefit or quality that has no fact behind it anywhere on the page.
5. **Defence pass.** For each candidate, make the best case that it is innocent (see below). The verdict is confirmed, or dismissed with a one-line reason. DEBRIS cannot be dismissed. Damaging sound prose counts as a failure on a par with missing a tell.
6. **Substance pass.** Separate from the tells; see below.

## Verify a hit

Run this on every scanner hit and every judgment candidate.

1. Open the line and read the whole sentence and its paragraph.
2. Inside a fixed string, quoted matter, a title, a proper noun, or a phrase under discussion? Leave it.
3. The right word, used once, with no neighbouring tells? Dismiss.
4. Normal for this medium, or allowed by the profile? Dismiss, citing the medium or the profile entry. If it will recur, propose the id for the profile's allowances.
5. A structure note describing the proper form for this genre (a runbook, a spec, a reference table)? Dismiss.
6. Otherwise confirm it, and note which way the fix goes.

`keep.md` lists what a person's writing sounds like. A candidate that matches one of those traits leans toward dismissal. One hit is noise; several categories firing in one passage is the signal.

## Substance

Raise a substance problem when:
- Nothing here needed the author: a web search would have produced it.
- There is no first-hand case, experience or evidence at all.
- A point repeats without going deeper.
- Stock industry framing stands where an argument should be.
- Social: a sales pitch posing as a lesson, or a personal story with a greeting-card takeaway.
- Email: the purpose is unclear by the end of sentence two; there is more than one ask; no quick reply is possible; something is vague enough to cost a round trip.

Measure substance by medium:
- blog, social: does the reader come away knowing something non-obvious, and did writing it need the author's background?
- email, IM: does the reader see the request at once, and do length and formality suit this relationship?
- docs: can a reader complete the task without guessing or going elsewhere, and are values and terms exact and consistent?
- creative: does each voice sound like itself, is it built from particulars, does it leave the reader room?

When the text has few tells and little substance, say so in those words. It is the most useful verdict a review can give, because a clean surface hides it from the author.

## Report

Write the report in this order. Every field is required; write "none" when a field is empty.

```text
Medium: <medium>, from <the signals that decided it>. Say if this is wrong.

Verdict: <one or two sentences. Separate surface tells from substance.
  Use "few tells, little substance" when it applies.>

Changes worth most (ranked):
1. <concrete change: what to move, cut, add or narrow, and where>
2. ...
(three to five items; each one a reader could act on without asking)

Confirmed problems:
- "<exact quote>" (<line or paragraph>) [<category:check>]: <which way the fix goes>
- ...

Only the author can supply:
- <the example, source, figure or counter-argument the text needs, and where>

Left in on purpose:
- <kept FLAGs with their reason; profile allowances used; medium norms>

Dismissed: <N> candidates. <one line only if a dismissal is instructive>
```

Fill "Changes worth most" from the four failures in SKILL.md first when they occur (unbacked claims, a buried result, a formula ending, a promise wider than its fact), since those survive a surface clean-up and cost the reader most. Then the substance problems, then surface tells in clusters. A tell that appears once rarely earns a place in the ranked list.

For a voice-match request ("does this sound like me"), add one line per profile trait: matches, or mismatches with the quote that shows it.

## Scores

Score only when the user asks. If you do:
- **Fit, 1 to 5:** how well the text serves this reader, in this medium, for its one job.
- **Substance, 1 to 5:** how much the reader gets that needed this author.

Each score carries a one-line basis that names the evidence. Scores never measure "likely to pass as human", and docs are never scored on sounding like a person. When the user disputes a score, ask which judgment they dispute and revisit only that one.

## Done

- Every candidate has a verdict: confirmed, or dismissed with a reason.
- Only confirmed items appear as problems.
- The report has every field above, in order.
- A report-only request left the text unchanged.
