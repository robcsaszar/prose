# Voice profile

How to learn a voice from samples, the format of `.prose/voice.md`, and how drafting, review and rewrite apply it. Other tools read and write the same file, so keep to the format exactly.

Contents: [Location](#location) · [Limits](#limits) · [Learn](#learn) · [File format](#file-format) · [Apply](#apply) · [Does this sound like me](#does-this-sound-like-me) · [Done](#done)

## Location

`.prose/voice.md` at the project root: the git root if there is one, else the working directory. Plain markdown that a person can edit by hand. When the file is absent, the default voice in `drafting.md` holds.

## Limits

A profile tunes conventions and protects habits. It never:
- relaxes SKILL.md's Facts and gaps section;
- weakens fact checks, fixed-string protection or accessibility;
- overrides this skill's NEVER rules;
- asks for imitation of some other named writer. Decline that part and work from the user's own samples.

## Learn

**Inputs.** Writing the author did without AI help. Best: three to five pieces, about 2,000 words or more combined, spread over the genres the profile will serve. Enough to start: one to three paragraphs the author picks as most like them. Record what was given in the file's preamble.

**Short targets.** For IM, and email under about 200 words, skip calibration unless a sample or a profile already exists.

**What to look for.** Turn each finding into its own `##` section (format below). Look for:
- Habits to protect: deliberate fragments, pet intensifiers, asides, breaking off mid-thought, signature openers. These survive rewrites and are never flagged in review.
- Words: how the reader is addressed (you, we, impersonal); spelling variety; words and linking words the author uses (kept in rewrites); words they never use, ordinary ones included (never added); jargon with its exact spelling and short forms.
- Build and rhythm: typical openings and endings, paragraph habits, the mix of sentence lengths, the transition words actually found (verbatim).
- Mechanics: lists or paragraphs, heading capitalisation, quote marks, dashes (how often, spaced or not), what gets bold or italics and how often, emoji, capitals, brackets, ellipses.
- Register per medium: how each sampled medium differs in formality, length, formatting and humour. This becomes each trait's `Applies to:` line.

Record the rough edges an editor would want to fix. They are the signature, and a profile that lists only virtues describes nobody.

**Evidence, never adjectives.** "Warm, direct voice" is not a trait. "Opens emails with the decision, before any greeting" is, because a reader can check a draft against it. A trait with no evidence is left out, and the default applies there.

**Register fit.** A sample calibrates only its own register. A breezy social voice must not leak into formal docs. Before applying a trait, check that its `Applies to:` line covers the target medium.

**Saving.** After the analysis, offer to write `.prose/voice.md`, creating the `.prose` folder if needed. Write only after the user agrees. If the path is not writable, hand the user the finished file to store.

**Updates.** For "learn from this one too", or a correction the user makes by hand: append new evidence lines dated today and update each `Record:` line. Never edit or delete an older evidence line. When new evidence contradicts a rule, prefer the later evidence: restate the rule (narrow it, or change its `Applies to:`) and keep every evidence line under it.

## File format

```markdown
# Voice profile

Samples: 4 pieces, about 3,200 words (3 blog posts, 1 email), author-written without AI help.
Calibrated: 2026-11-02

## Opens on the decision, then gives the reason
Applies to: email, im
Record: 2 for, 1 against
- 2026-11-02 sample: all three status emails open with the decision (q3-update.md:1)
- 2026-11-09 pick: chose the variant that led with "We're shipping Friday" (release-mail.md:1)
- 2026-11-20 correction: moved the reason above the decision in a reply to a new client (reply.md:3)

## Writes "okay", never "OK"
Applies to: all
Record: 1 for, 0 against
- 2026-11-02 sample: "okay" six times across four samples, "OK" never (pasted)

## Scanner allowances
- heard:em-dash: spaced dashes in 9 of 11 blog paragraphs (essay-1.md:4)

## Rejected directions
- 2026-11-09: jokier openings for launch posts (launch-post.md:1)

## Instructions
- "Never call our customers users." (2026-11-02)
```

The parts:
- **Preamble**, before the first `##`: a `# Voice profile` title, a `Samples:` line (how many, which genres, total length, confirmed author-written) and a `Calibrated:` date.
- **One `##` section per trait.** The heading is the rule as a checkable statement. Then exactly these lines, in order:
  - `Applies to:` the media it covers (`blog`, `social`, `email`, `im`, `docs`, `creative`), or `all`.
  - `Record: N for, M against`, counting the evidence lines below.
  - Evidence lines, oldest first: `- YYYY-MM-DD <kind>: <what> (<file>:<line>)`. For pasted text with no file, write `(pasted)` in place of the location.
- **Evidence kinds:**
  - `sample`: seen in a writing sample the author gave.
  - `pick`: the user chose one variant over others.
  - `blend`: the user combined variants; the line says which part they kept.
  - `reject`: the user turned a variant down; the line says what the variant did.
  - `correction`: the user edited the text by hand; the line says what changed.
- A line counts **for** the trait when the author's choice agrees with the rule, and **against** when it contradicts it. A `reject` of a variant that broke the rule counts for. Write `<what>` so a reader can tell which way it points.
- **`## Scanner allowances`:** lines `- <rule-id>: <evidence>`, with the id copied exactly as the scanner prints it. The scanner reads this section through `--profile`.
- **`## Rejected directions`:** lines `- YYYY-MM-DD: <direction the user turned down> (<file>:<line>)`. Never offer these again.
- **`## Instructions`:** the user's own words, quoted exactly, each with its date. Never paraphrase them.

## Apply

When the profile exists:
- Read all of it before any drafting, review or rewrite.
- It replaces the default conventions (dash tolerance, quote marks, favourite phrases, register per medium) inside the limits above.
- Use only traits whose `Applies to:` covers the target medium.
- Scan with `--profile .prose/voice.md`. The scanner applies every id under `## Scanner allowances` as an `--allow`, and still never hides DEBRIS.
- **Draft:** follow every applicable trait and every instruction; steer clear of every rejected direction.
- **Review:** a catalogue hit that matches a profile entry is dismissed, citing the entry by its heading.
- **Rewrite:** never swap profile vocabulary for a blander synonym; protected habits stay, even when a check would otherwise remove them.
- When a hit keeps firing on the author's legitimate phrase, propose a `## Scanner allowances` line with its evidence. Write it only when the user agrees.

## Does this sound like me

Compare the text trait by trait, using only traits whose `Applies to:` covers its medium. For each trait, report matches, or mismatches with the quote that shows it. Then list any instruction the text breaks and any rejected direction it takes. With no profile, say so and offer to learn one from samples; do not judge against a voice you have not recorded.

## Done

- Every trait section carries at least one dated evidence line and a `Record:` that matches its lines.
- No trait exists without evidence.
- The preamble records what samples were given.
- The user has the profile saved at `.prose/voice.md`, or in hand.
