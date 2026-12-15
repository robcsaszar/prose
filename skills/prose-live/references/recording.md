# Recording

Which voice.py calls each outcome makes, and how to word them. Every batch runs first on a copy of the profile, and on `.prose/voice.md` only after the user says yes to the diff it made.

## Contents

- [Before any write](#before-any-write)
- [Trial run](#trial-run)
- [Wording a trait](#wording-a-trait)
- [Outcome to calls](#outcome-to-calls)
- [Which way a line counts](#which-way-a-line-counts)
- [Example](#example)

## Before any write

| The thought | What holds |
|---|---|
| "They picked option 2, so they want it saved and applied." | A pick is evidence. Saving it and applying it are two more questions. |
| "I'll write the traits and they can delete the wrong ones." | voice.py never deletes; a wrong line stays until the user removes it by hand, and prose follows it meanwhile. |
| "These three paragraphs clearly show the voice." | Say the word count. A thin candidate is written only when the user confirms it knowing it is thin. |

## Trial run

A `--dry-run` diffs each call against the file as it stands, so a batch of dry runs shows a new file created once per call and a `Record:` count that misses the calls before it. Run the batch on a copy instead:

1. Run `mktemp -d` once and use the folder it prints as `<trial>`; a shell variable may not last from one command to the next.
2. Copy `.prose/voice.md` to `<trial>/voice.md` when the profile exists. When it does not, the first call creates the copy with its preamble.
3. Run every call of the batch, in order, with `--file <trial>/voice.md` after the command name.
4. Show `diff -uN .prose/voice.md <trial>/voice.md` as the one diff for the batch.
5. On a yes, run the same calls in the same order without `--file`. The same calls on the same file write the same bytes, so the diff from step 4 then prints nothing; if it prints anything, show it to the user.

## Wording a trait

- **Heading.** The rule as a checkable statement, no wider than the evidence. One pick on a save toast shows a habit for confirmations, so write `Confirmations name the result in two or three words` and leave `Writes short copy` alone.
- **Existing traits.** Take headings from `voice.py show` and pass them character for character. voice.py matches on the heading, and a near-copy starts a second trait.
- **`--applies-to`.** Give the target's medium when the trait is new. Leave it off for an existing trait unless the user widens or narrows it: on an existing trait the flag rewrites its `Applies to:` line.
- **`--what`.** What the author did, with the competing text quoted, worded so a reader can tell which way it points. Put counts and globs here (`headings in sentence case: 14 of 14, docs/*.md`). A value that holds both quote styles goes in as `$'…'`, with each single quote written `\'`.
- **`--where`.** One `path:line`, or `pasted`. Never a range or a glob.
- **One line per decision.** One line per trait per bench outcome, and one per trait per batch of samples, whatever the number of occurrences. `Record:` counts decisions, and a stack of lines from one sample makes a trait look settled when it is not.

## Outcome to calls

| Outcome | Calls |
|---|---|
| Pick | `add-evidence --kind pick` on the trait the winning direction tested. For a losing variant that differed from the winner on one clear axis an existing trait covers, `add-evidence --kind reject` on that trait. |
| Keep the current text | One `add-evidence --kind pick` per variant, on the trait the current text shows on the axis that variant pushed. Skip a variant that moved two axes; its result is unclear for both. |
| Blend | `add-evidence --kind blend` on each trait the kept parts show; `--what` says what came from which variant. |
| Edited variant, or a hand correction | `add-evidence --kind correction`; `--what` says what the user changed and from what. |
| Reject all | `reject-direction --direction TEXT --where WHERE` for the direction the user turned down. |
| Confirmed sample candidate | `add-evidence --kind sample` with measure's `trait`, `what` and `where`, or the ones agreed for a read trait; then one `samples --text` call for the batch. |
| Keep always, whole rule (the user wants it off for all their writing) | `allow --rule ID --evidence TEXT`, with the id as the scanner printed it and the evidence naming where the habit shows. |
| Keep always, one phrase or context (the rule keeps watching the rest) | `add-evidence --kind pick` on a trait naming the phrase and its context, with the rule id in `--what`. |
| The user states a rule | `instruct --text TEXT`, their words exactly. |

The `samples --text` line follows the profile's preamble format: how many pieces, about how many words, which genres, and that the user confirmed writing them without AI help. Example: `3 pieces, about 1,400 words (2 docs pages, 1 email), author-written without AI help.`

## Which way a line counts

A line counts for its trait unless `--against` is passed.

- The user chose text that follows the trait: for.
- The user chose text that breaks the trait, or turned down text that follows it: `--against`.
- The user turned down text that breaks the trait: for, with kind `reject`.

When a pick contradicts a settled trait, say so before recording, and ask whether the trait is narrower than its heading (one context, one medium). If it is, propose a new, narrower trait for the new evidence; the old lines stay where they are.

When showing the trial diff for a new trait, say what it rests on: "This trait rests on one choice. prose follows it in docs from the next job; the bench holds it fixed once it has at least 2 for and more for than against. Write it?"

## Example

The user picked variant 1 (`Recipe saved`) from the table in bench.md. The profile has no trait for confirmations and a settled trait `Uses no exclamation marks in UI copy`.

```bash
python3 <skill-dir>/scripts/voice.py add-evidence --file <trial>/voice.md \
  --trait "Confirmations name the result in two or three words" \
  --kind pick --applies-to docs \
  --what "chose 'Recipe saved' (shorter) over 'You saved this recipe' and 'Your recipe is saved.'" \
  --where src/locales/en.json:41
```

Variant 3 kept the trait on exclamation marks and lost on length, not punctuation, so no reject line goes under that trait: the loss points at length.
