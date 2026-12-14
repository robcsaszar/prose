# Doc types

Checks for four kinds of technical document, plus the checks every doc shares. The general docs rules (one action per step, one name per concept, defined terms, identifiers kept exact) are in the docs Medium rules of drafting.md; the docs tells are in media.md. This file adds what each doc type needs on top of them.

Each check gives its id, the catalogue category in brackets, the test, when it does not apply, and the fix. Every check runs when drafting and when reviewing unless it says "Review only".

The checks say what a complete entry covers. When the brief lacks a fact a check asks for, that check becomes a question for the author, listed after the deliverable. Never add a section, line or flag detail (exit status, environment variables, docs link, ranges, failure behavior) whose only content would be a marker; the shipped text states what is known and nothing else.

Contents:
- Checks for every doc
- Reference docs
- CLI help text
- Release notes and changelogs
- Migration guides

## Checks for every doc

**doc-trace-facts** (`hiding`). For every command, option, parameter, default, limit and described behavior in the draft, name where it came from: the code, real help output, a test, or the user. A literal with no source fails. A model fills gaps with plausible flags and defaults that read as authoritative, and the reader can't tell them from real ones.
- Never skip.
- Fix: verify it, or leave the literal out and ask the author. Keep `[ADD: verify <the fact>]` in the text only where a sentence cannot stand without it (a breaking change that must name the minimum version). Never smooth a gap into confident prose. Never delete a fact the user supplied because the code doesn't confirm it; keep it and add a check to the author's list instead.

**doc-deprecation-agrees** (`unread`). Review only. Collect every mention of one deprecation: the reference note, the changelog entry, the migration guide, the runtime warning text. Every one of them must name the same successor and the same version or date when the old item goes away. A mismatch is wrong information, not a wording slip.
- Does not apply: the deprecation appears in one place only.
- Fix: make every mention match the source of truth, which is the code or the user.

**doc-notice-earns-box** (`flat`). A note, caution or warning box appears only when it changes what the reader does next, and a section holds at most one. Search for `Note:` and `Note that`, and look for two callouts in a row or a callout that changes no action. Stacked boxes teach readers to skip all of them, including the one that matters.
- Does not apply: a real risk of data loss or an irreversible action. That box stays, at the most severe level the doc set has.
- Fix: fold the information into the sentence it belongs to.

**doc-page-has-one-job** (`elsewhere`). A page answers one kind of question: learn by following along, do one task, understand how something works, or look up exact facts. A page that interleaves explanatory paragraphs, numbered steps and a field table serves none of those readers.
- Does not apply: a README or a landing page, which orients and links out.
- Fix: split the page along those lines and cross-link the parts. Adding headings to a mixed page does not fix it.

**doc-says-what-it-skips** (`elsewhere`). The opening of a task or concept page says who it is for, what they can do afterward, and what it does not cover, linking to the page that does cover it. Models leave out the not-covered sentence, and it is the one that tells a reader arriving from search that they are on the wrong page.
- Does not apply: reference entries; short pages whose title already settles the scope.
- Fix: add one sentence of non-scope with a link.

**doc-sample-is-usable** (`unread`). Each code sample has a lead-in sentence saying what it does, runs as shown (no missing import, no undefined name), explains each placeholder right after the block, and shows the expected output when output is how the reader knows it worked. Look for a bare code block with no lead-in, a placeholder with no explanation, and a placeholder the reader could type literally.
- Does not apply: fragments marked as partial. Samples with no visible effect skip the output part.
- Fix: add the lead-in, the placeholder explanations and the output block. Use one placeholder style across the doc set, the project's own if it has one.

## Reference docs

Library functions, docstrings, configuration keys and HTTP endpoints.

The reader comes to look up one entry partway through a task, get the exact contract, and leave. They scan by position and pattern, not by reading prose.

Decide before writing:
- What is public. The language's export rules decide it, not what the author meant to expose. That set is the coverage target.
- Which facts the signature can't carry and so need a sentence: side effects, cost, whether concurrent calls are safe, ordering guarantees, and lifecycle (create once and reuse, or create per call).
- One fixed set of sections per kind of entry, identical across every entry. For a function: summary, parameters, return value, errors. For an endpoint: parameters grouped by where they go, response, errors.
- Whether to restate defaults. Restate them where the signature is out of view (endpoint tables, configuration pages, help text). Skip them where generated docs already show them.

**ref-nothing-returned** (`hiding`). For every lookup, search or filter, the entry says what comes back when nothing matches: null, an empty collection, or an error. These are different contracts, and a caller who guesses wrong crashes. Models almost always leave this out.
- Does not apply: calls that can't come up empty.
- Fix: one sentence naming the no-match value.

**ref-every-error** (`hiding`). Every error the call can raise is listed, one per line, each with the condition that triggers it. Compare the raise or throw sites in the code with the documented list. Argument checks that fire before any network or disk work count too.
- Does not apply: interfaces with no exceptions. Document their error return values the same way instead.
- Fix: add the missing errors. Match the phrasing to whether the doc generator inserts the exception keyword itself.

**ref-value-bounds** (`hiding`). Every duration, size, rate, amount or count states its unit, its valid range if it has one, whether it is optional, and its default. A description that only repeats the name (`timeout: the timeout`) fails, and so does a numeric parameter with no unit. Money in minor units such as cents gets a worked conversion.
- Does not apply: unitless identifiers and opaque strings.
- Fix: add the unit, the range, whether it is optional, and the default.

**ref-flag-both-ways** (`hiding`). A boolean parameter or flag says what happens when it is on and when it is off. `Whether to force deletion` leaves out the off case, which may be that the call fails when the target is not empty. Phrase action flags one way and state flags another, and hold each phrasing across entries.
- Does not apply: the off case really is "nothing happens".
- Fix: add the off-case sentence.

**ref-deprecated-points-forward** (`hiding`). The first sentence of a deprecated entry names what to use instead. The second says when the old one goes away, by version or date. Then comes a one-line concrete swap. The old description stays below for people maintaining old code. When there is no replacement, the entry says what to do instead. `Do not use` with no identifier after it fails.
- Never skip.
- Fix: replacement first, removal second, swap third. Then run doc-deprecation-agrees.

**ref-full-coverage** (`hiding`). Every public element has an entry. Diff the export list against the documented entries. The usual gaps are enum members, constants, fields and package-level error values. Readers treat an undocumented element as unsupported or absent.
- Does not apply: the user scoped the job to part of the surface.
- Fix: add the entries, one line each if that is all they need.

**ref-absent-means-none** (`hiding`). Review only. On pages built from repeated sections, a missing section reads as "this has none". Find any entry missing a section its siblings have.
- Does not apply: the absence is true and the convention is understood.
- Fix: keep the section, with one row or `None`.

By default: open each summary with what the call does, not with its name or `This method`; use third person in entries and the imperative only in usage notes; keep one tense across the set.

Leave out: narrative, design history and rationale (link a concept page instead); tutorial steps; opinions; type information the generator already renders.

## CLI help text

Help output and usage lines.

The reader comes to find the exact invocation for one job, right now. A second reader is a script that branches on the result.

Decide before writing:
- Notation. Follow the tool's existing commands and its ecosystem's convention for optional, alternative and repeatable arguments. Pick one placeholder style.
- Whether exit codes matter. List them when there are more outcomes than success and failure, or when scripts will branch on them.
- Which examples. The most common invocation, plus the combination people get wrong.
- What stays in help. Help gives the contract; long explanation becomes a link to the docs.

**cli-usage-complete** (`hiding`). The usage line shows every positional argument and marks optional parts, alternatives and repetition. Placeholder names match across the usage line, the flag list and the examples. A usage line with no positionals for a command that takes one fails, and so does a placeholder spelled two ways.
- Never skip.
- Fix: rebuild the usage line from the real parser definition (doc-trace-facts).

**cli-flag-contract** (`hiding`). Each flag that takes a value shows a value placeholder, its default, its allowed values or range, and any environment variable that sets it. A description that repeats the flag name fails, and so does a valued flag with no default.
- Does not apply: pure switches. They still need ref-flag-both-ways.
- Fix: fill the gaps from the parser. With no parser or other source, ask the author.

**cli-failure-behavior** (`hiding`). The description says what the command changes and what happens if it fails partway: it stops, rolls back, or leaves partial state. Exit codes are listed when the decision above calls for them. Models describe only the run where everything works.
- Does not apply: read-only commands.
- Fix: one or two sentences on side effects and partial failure, then a list mapping each exit code to its meaning, when those facts are known. When they are not, ask the author.

By default: a one-line synopsis that states the result, `-h/--help` listed, examples present.

Leave out: praise words in the synopsis; history; every edge case; flags that exist only for internal use.

## Release notes and changelogs

The reader comes to decide whether an upgrade is safe and what they must change. They read the versions between theirs and the target, then leave. They have three questions: what changed, does it touch me, what do I do. The third is the one drafts leave unanswered.

Decide before writing:
- Changelog, release notes, or both. A changelog lists every user-visible change, by category, for every version. Release notes cover one notable release: the few changes that matter, the actions needed before upgrading, and known open problems. When both exist, each links to the other.
- What counts as user-visible. Could a user notice it without reading the source? If not, leave it out.
- One marker for breaking entries, used throughout the file and kept inside the project's category scheme, so tools that parse the categories still work.
- One grammatical form for entries across every version. Follow the file's existing order, date and link conventions.

**rn-breaking-leads** (`flat`). Breaking entries come first in their version, carry the file's breaking marker, and each one says what the reader must do. For every entry, ask: could existing correct code, configuration or environment give a different result after the upgrade? If yes, it is breaking. Two kinds get missed:
- A behavior change with an unchanged signature: a different ordering, a different default, a different error. Models file it under ordinary changes. For a changed default, give the old value so the reader can set it back explicitly.
- Dropped support for a runtime, platform or dependency version. The entry names the minimum supported version and the step to take. Without both, a reader on an older version has no way to know if the change affects them.

```text
Weak:  Kestrel runtime 16 is unsupported.
Fixed: Requires Kestrel runtime 18 or later. Upgrade the runtime first;
       on 16, install fails with an engine error.
```

- Does not apply: pre-1.0 projects that state they make no compatibility promise. Still mark each entry and give its action.
- Fix: mark it, move it up, and add the action in one line, or link to the part of the migration guide that covers it. When a release breaks more than one thing, open the version with a short numbered list of the required actions, in the order the reader should do them.

**rn-entry-has-consequence** (`empty`). Each entry names what changed (in code font), the condition under which the reader is affected, and the action to take, or says plainly that no action is needed. `Various improvements`, `Bug fixes and performance improvements`, `Minor fixes` and `Improved stability` fail, and so does any entry a reader can't map to their own code.
- Does not apply: an entry that costs the reader nothing, such as a typo fix in output text.
- Fix: add the affected surface, the condition and the action. Replace "improved", "faster" or "better" with the mechanism or the measured number.

**rn-not-a-commit-log** (`unread`). Each entry is a change a user could notice; a commit is not an entry. Commit prefixes (`feat:`, `fix(`, `chore:`), `Merge pull request`, lines that start with a short hash, internal module names a user never imports, and refactor, test or build-pipeline items all fail.
- Does not apply: a project whose stated convention is a generated raw log. Then don't call it release notes.
- Fix: merge commits into changes, drop internal work, and split a pull request that did two user-visible things into two entries.

**rn-deprecation-complete** (`hiding`). A deprecation entry gives the exact replacement, the version or date when the old item is deleted, and how the replacement behaves differently, if it does. When the removal ships, its entry points back to the version that deprecated it. Run doc-deprecation-agrees as well.
- Never skip.
- Fix: add the missing part.

**rn-fix-names-range** (`hiding`). A fix for a bug that shipped across several releases names the affected version range, so a reader on an older version can tell it applies to them. A security fix says who was exposed: which configuration or usage.
- Does not apply: a bug introduced and fixed in the same release.
- Fix: add the range or the exposure condition.

By default: newest first, unambiguous dates, no empty category headings.

Leave out: internal refactors; test and pipeline changes; commit hashes as content; announcement tone (`excited to`); features not yet shipped.

## Migration guides

The reader comes to move a working codebase from one version or API to another, know for sure when they are done, and be able to back out.

Decide before writing:
- Scope and title. One path, from one named version or API to another, with both ends in the title. A title like "Upgrade guide" with no versions fails.
- How the reader proves they are done. A tool check (a lint rule, a dry run of an automated rewrite, a test command) beats looking the code over.
- What can't be undone: data written or schema changed by the new version.

**mg-opening-scopes** (`elsewhere`). The opening says which projects need this guide (versions, or use of a specific API), what changes, and a rough effort. Preconditions come before the first step: check the current version, have a clean working tree or a backup, set any flags. A precondition that first appears inside a step fails.
- Never skip.
- Fix: move the preconditions up and add the applies-to sentence.

**mg-step-shows-edit** (`hiding`). Each step makes one change and shows the code before and after it. A step that describes the edit in words without showing it fails, because the edit is the content.
- Does not apply: steps that are only commands (install, run). They show the command.
- Fix: add the before-and-after pair.

**mg-proves-done** (`hiding`). The guide ends with a check the reader runs and the output that means success. Without it, a finished migration and a half-finished one look the same.
- Never skip.
- Fix: add the command and its expected output.

**mg-way-back** (`hiding`). The guide explains how to return to the prior release, and which effects are one-way: data the new version wrote, migrations the old version can't read. Models leave out the one-way part.
- Does not apply: changes with no state, such as pure renames. They still get a one-line rollback.
- Fix: add the rollback steps and say plainly what can't be reversed.

Leave out: the full rationale (one line, then link the release notes); alternate paths beyond one sentence; changes that need no action from the reader.
