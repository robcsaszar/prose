# Variant bench

How to choose directions, what every variant must keep, and how to show the bench. Loaded before the first bench of a session.

## Contents

- [Choosing directions](#choosing-directions)
- [What every variant keeps](#what-every-variant-keeps)
- [Showing the bench](#showing-the-bench)
- [After the outcome](#after-the-outcome)

## Choosing directions

A bench is a test. Each variant asks the user one question about their voice, so the pick says which answer they prefer.

- **Axes.** A direction pushes the text along one axis: length; what comes first (the action, the result or the reason); person (you, we, impersonal); contractions; formality; concrete versus general (what the reader sees or does, against a summary); punctuation (exclamation marks, dashes, a closing full stop on a label); sentence versus fragment. A pole the scanner flags, such as dashes (`heard:em-dash`), may still be shown: its FLAG stays because the rule is the axis under test, and the variant's what-changed line names it.
- **Settled or open.** An axis is settled when a profile trait covers it, its `Applies to:` covers the medium, and its `Record:` has at least 2 lines for and more for than against. Every variant follows settled axes. Every other axis is open.
- **One axis per variant.** Push one open axis and hold the rest at the current text, so a pick points at one trait. When a direction has to move two axes at once (shorter often means plainer), name both, and treat the pick as unclear for both.
- **Closest to profile.** When the profile settles most axes for this medium, one variant may apply every trait at once. Picking it confirms those traits.
- **No profile.** Choose the axes on which the current text falls shortest of the medium's section of `media.md`.
- **Rejected directions.** Skip every direction under `## Rejected directions` and anything close to one: a rejected "jokier openings" also rules out a "playful lead".
- **Names.** Two to four words naming the axis and its pole: `Shorter`, `Result first`, `Addresses you`, `No exclamation`.

## What every variant keeps

- Fixed strings, byte for byte: placeholders (`{name}`, `%s`, `%1$d`, `{{count}}`), whole ICU blocks such as `{count, plural, one {# file} other {# files}}`, HTML tags and entities, key names, keyboard keys, product and feature names. A variant that needs a new placeholder is a code change; say so instead of writing it.
- Every fact, and only those facts. A confirmation may not gain a location, a time or a next step the original does not state.
- The original's length, give or take a word, for buttons, labels, tabs and other short UI strings, unless length is the axis or the user lifts the limit. A longer label can wrap or be cut off on screen.
- Everything `keep.md` lists under Always keep.

## Showing the bench

Head the bench with the location, the kind and the medium. Row 0 is the current text, so keeping it is one of the choices.

For short UI strings, one line each, use a table:

```text
src/locales/en.json:41  (ui, medium docs)

| # | Direction      | Text                                     | What changed                           |
|---|----------------|------------------------------------------|----------------------------------------|
| 0 | Current        | Your recipe has been successfully saved! |                                        |
| 1 | Shorter        | Recipe saved                             | Cut to the object and its new state    |
| 2 | Addresses you  | You saved this recipe                    | Made the reader the subject            |
| 3 | No exclamation | Your recipe is saved.                    | Kept the sentence; dropped "!" and "successfully" |
```

For a paragraph or a section, use numbered blocks:

```text
docs/install.md:12  (docs, medium docs)

0. Current
   Before installing Larkspur, it is important to make sure your machine meets the requirements below.

1. Result first
   Larkspur runs on any machine that meets the requirements below. Check them before you install.
   What changed: opens on what the reader gets, then gives the check.

2. Shorter
   Check the requirements below before you install Larkspur.
   What changed: one sentence; cut the "it is important to" frame.
```

Close with one line of choices: pick a number, blend ("1 with 3's ending"), edit one, keep 0, or reject all.

## After the outcome

- **Pick, blend or edit.** Go to SKILL.md Recording, then Applying text. When the outcome needs both a profile write and a file edit, ask them as two numbered questions in one message.
- **Keep 0.** Record it as a pick of the current text on each variant's axis, as recording.md's table says; nothing changes in the file.
- **Reject all.** Ask in one question what missed. Record the direction the user names as a rejected direction (on their yes), then offer a fresh bench that avoids it. If they name nothing, list the direction each variant pushed, and record only the ones the user says missed, on their yes.
