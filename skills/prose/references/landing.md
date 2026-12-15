# Landing and assumed knowledge

Two procedures a reviewer runs on a draft. The first tests whether the main idea reaches the reader. The second finds what the writer knows and left unsaid. A writer rereading their own draft finds neither, because memory fills every gap. So before running either one, write down who the reader is and what they know before they start, and run every step as that person.

Run the steps in order. For each step that fails, record its id, where in the draft it fails, and what the reader would miss or get wrong. The category key in brackets says where the finding goes in the catalogue.

## Does the idea land

Run this on arguments, explanations, proposals, announcements and essays. Skip it for reference entries, changelogs and procedures: that reader came to look something up, and these questions add noise.

1. **land-cold-restatement** (`empty`). Read the draft once. Write the one sentence a reader with no prior context would give if asked what it says. Then write the writer's intended point in one sentence, and compare the two. If they differ, the point did not land. If you can't write the intended point as one sentence, or you find two or three candidates, none of them will land.
   - Does not apply: a piece that is honestly a list of independent items.
   - Fix: choose one point. Make the others support it, or cut them.

2. **land-point-survives-early-stop** (`flat`). Read only the title, the first paragraph, and the first sentence of each section. Is the main point there?
   - Does not apply: narrative and creative pieces, where withholding is the craft.
   - Fix: move the point up. Background follows it.

3. **land-swap-test** (`heard`). Take the main sentence and put a competitor's or a neighboring team's name in place of the subject. If the sentence is still true, it says nothing. Shortness does not save it; a short sentence can be empty. Then ask whether a reader could make a real decision from this sentence with the writer absent.
   - Never skip.
   - Fix: name what is specific to this subject: a number, a constraint, or a choice that rules something out.

4. **land-assumption-named** (`steered`). Name the belief the reader holds now that this piece changes. If there is none, ask why they would keep reading. If the piece opens by correcting a belief, check that real readers hold it. An opener that knocks down a belief nobody holds (`Most people think X. They're wrong.`) is a formula. Any surprise must resolve into the main point, with evidence behind it.
   - Does not apply: docs and reference.
   - Fix: state the actual prior belief plainly and correct it with evidence. Don't add a rhetorical hook.

5. **land-observable-claim** (`hiding`). For each key claim, ask whether someone could watch it happen or count it. Each abstract noun (efficiency, alignment, visibility) needs a concrete instance nearby. A large total or percentage gets translated into a unit the reader lives with (per week, per request, per person), by real arithmetic on the real figure.
   - Does not apply: claims that are abstract by nature and defined in the text.
   - Fix: put the instance or the converted figure next to the abstraction. Never invent a number to sound precise. If the figure isn't in the material, keep the sentence to what is known and ask the author for it.

6. **land-reader-can-check** (`sold`). Why would this reader believe the central claim? Prefer evidence they can verify themselves (a command to run, the data, a link, a trial) over an endorsement. An authority counts only when it is relevant to this exact claim. One case showing the hardest situation handled covers the easier ones better than several weak cases. Then compare the claim's reach with the evidence's reach. A claim wider than its evidence is an overclaim even when the evidence is real.
   ```text
   Evidence: the export format is fixed for the 4.x series.
   Supports: files you export from 4.x will open in every 4.x release.
   Overclaim: upgrading will never break your files.
   ```
   - Does not apply: claims the reader already accepts.
   - Fix: add the checkable evidence, or narrow the claim to what the evidence supports.

7. **land-stakes-for-reader** (`elsewhere`). Does the piece say what changes for this reader (their time, their risk, a decision they face), and not only what the thing is? When the aim is action, one concrete affected person or case beats an aggregate.
   - Does not apply: neutral explainers.
   - Fix: add the consequence sentence. Any person or case must be real or labeled as a composite, and the pain must not be inflated.

8. **land-case-shows-how** (`empty`). When the piece argues for a behavior, does at least one worked case show the situation, the decision point, the obstacle, and how it was handled, beyond the outcome? A teaching case needs the steps. A motivating case needs the result.
   - Does not apply: short messages; reference.
   - Fix: add the decision point and the how, or cut the anecdote. Don't invent details to fill it.

9. **land-analogy-fits** (`elsewhere`). For each analogy, check four things. This reader knows the source domain, not only the writer. It matches the target's structure, not only its surface. The text says where it breaks before the reader finds out. It brings in no wrong assumptions; a `the X of Y` comparison carries the source's baggage.
   - Never skip.
   - Fix: change the analogy, state its limit, or drop it and explain directly.

## Assumed-knowledge check

The writer knows the subject, so the gaps they can't see are the ones that block the reader. Run this on any piece whose reader is outside the writer's team, and always on onboarding docs, handoffs and procedures.

1. **ck-clean-start** (`elsewhere`). List what the piece assumes the reader already has: installed tools, access, accounts, configuration, earlier decisions, earlier messages in a thread. For a procedure, walk it from a fresh environment, not the writer's configured one. The step that went without saying (install, sign in, which directory to run from) is the one that's missing.
   - Does not apply: a thread reply to people who were there.
   - Fix: add the prerequisites up front, or link them.

2. **ck-outside-signal** (`elsewhere`). Use evidence from outside the writer's head. If a reader outside the team is available, have them restate the piece and say what they would do next. If people keep asking a question the doc already answers, the doc fails at that spot. With no reader available, play one: after each paragraph or step, write what a newcomer would do next, and flag every place where the answer is "ask someone".
   - Never skip.
   - Fix: rewrite each flagged spot.
