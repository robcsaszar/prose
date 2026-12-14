# Drafting

Inputs, the default voice, the drafting checks by category, the guards, and how each medium shapes a draft. The checks are silent: run them, fix what fails, and print the audit only when the user asks.

Contents: [Inputs](#inputs) · [Default voice](#default-voice) · [Checks](#checks) · [Guards](#guards) · [Medium rules](#medium-rules) · [Done](#done)

## Inputs

Settle these before writing. Ask only for a gap that changes the result; for short email and IM, infer.

- What the reader can do, decide or feel after reading.
- The text's one job: to inform, to win agreement, to teach a task, to entertain, or to get the reader to act (sign up, buy).
- What this reader believes that is incomplete. That gap is the point worth making.
- Register, and whether it must stay level from start to end.
- Medium (detected as SKILL.md describes).
- For a long piece: one case, example or consequence strong enough to carry the whole thing. If you cannot name one, the piece is not ready. Say what is lacking and ask.
- The voice profile, if `.prose/voice.md` exists.

Then decide, before the first sentence:
- Task text (docs, email, IM, answers) leads with the answer or the next action.
- A long piece gets its spine and its ordering principle now (see the spine and stock-arc checks).
- Format comes from the medium, not from preference.
- Whether the genre wants a visible writer (see the stance check).

## Default voice

With no profile: declarative sentences; subject and verb near the front; mostly short-to-mid sentences with an occasional very short one; open on a fact or a claim; close on what follows from it, never on a recap.

## Checks

Each check: what it catches, the test, when to skip, the fix. SHORT marks checks that also run on pieces of about 150 words or less; every check runs on longer ones. Media: all unless listed.

### unread

**Chat leftovers** (SHORT). Offers of further help, compliments on the question, sign-offs to whoever asked. Test: scanner DEBRIS, then read the first and last sentences. Skip: never. Fix: delete; begin at the answer and stop when it ends.

### sold

**Label without a yardstick** (SHORT). An approving word on a quantity (healthy, strong, fast, within range, realistic), or a cut-off invented to look like analysis. Test: name the yardstick for each label: a plan, an earlier period, a cost floor, a published benchmark. None named: fail. Skip: the yardstick is on the page or came from the user. Fix: add it, or drop the label and give the number bare. Neither a profile nor the user's preference waives this check.

> Fails: `Onboarding completion is healthy at 64%.` Passes: `Onboarding completion is 64%, up from 51% in March.`

**No limits stated.** Launch posts, product posts and docs that claim total coverage. Test: does the text admit one thing the product cannot do? Skip: creative, IM. Does not apply: a text whose claims are already bounded, such as a list of what is supported. Fix: state the chief known limit and what the reader should do about it; when none is known, ask the author. Media: blog, social, docs.

### steered

**Staging budget** (SHORT). Devices that announce importance in place of showing it: a question answered in the next breath, denials of options nobody raised, suspense set-ups, invitations to picture a future, analogy lead-ins that ask the reader to see X as Y. Test: count them across the piece. Skip: dialogue in fiction. Fix: keep one per piece at most; turn the rest into plain statements.

**Claimed obvious** (SHORT). Sentences assuring the reader that something is simple, plain, obvious or settled. Test: does the text demonstrate it? Skip: quoted speech. Fix: demonstrate it, or delete the assurance.

**Cheap admission.** A confessed bias or weakness that names a temperament, not a choice, and costs the writer nothing. Test: would it change what a reader does or believes? Skip: real disclosures (a conflict of interest, an error with consequences). Fix: cut, or name the actual choice or mistake. Media: blog, social, email.

**Body for feeling.** Emotion carried by a stock bodily sensation rather than by what happened. Test: could the event and its cost replace the sentence? Skip: a precise observed detail; fiction where the sensation is particular. Fix: say what happened and what followed.

**Explained ending.** A paragraph or piece that closes by telling the reader what the lines before it already showed, or by weighing the pain against the payoff. Test: delete the last sentence; if nothing is lost, it stays deleted. Skip: a docs summary for readers who land mid-page. Fix: delete. In fiction this is the strongest single tell.

### empty

**Something to grasp** (SHORT). A paragraph with nothing a reader could check or picture. Test: each substantial paragraph holds at least one of: a checkable detail; words quoted from someone; a figure beyond a date or version; a decision, moment or conversation named; a proper noun one could look up; in criticism or reporting, a change seen in practice. These do not count: emphatic adverbs standing in for claims, a bare name or date with no consequence, vague quantity words, "the usual pattern" phrases, vague-impact phrases. A paragraph whose strongest item is a name plus a date still fails. Skip: IM and short email need one per message, not per paragraph. Fix: the real detail, or ask the author for it. Media: blog, social, email, IM; docs need exact values instead.

**One case.** Analysis, reviews, criticism or reporting made only of category summary. Test: is one paragraph built around one example or one observed consequence? Skip: reference docs, procedures. Fix: rebuild a paragraph around one case. Media: blog, social.

**Spine.** A long piece with no carrying example and no governing claim. Test: before drafting, name the example; after, state the organising idea in under six words and the main claim in one sentence. Skip: short pieces, reference docs. Fix: choose both and restructure around them. Media: blog, long email.

**Labelled crates.** (a) Paragraphs made mostly of names, milestones, feature nouns or category labels. (b) A piece where each paragraph fits a one-word tag (context, how it works, effects, reaction, wrap-up) and none depends on another. Test: tag every paragraph; tags that barely overlap mean crates. Skip: reference pages and changelogs, where the list is the content. Fix: (a) pick one change and trace what it caused; (b) make one paragraph lean on another. Media: blog, long email.

**Abstract first.** An opening diagnosis with nothing concrete yet in hand. Test: does evidence arrive right after the first general claim? Skip: task text, docs, email, news, where the conclusion goes first. Fix: the event, where it showed, the constraint that mattered, what changed; meaning comes last. Media: blog, social.

**Reflex connectors.** Sentences opened by additive or emphatic linking adverbs out of habit. Test: remove the adverb; if the sentence still follows, it was decoration. Skip: a genuine logical turn. Fix: delete it and link through reference (a pronoun, the repeated noun).

### hiding

**Claim status.** Claims whose standing the reader cannot judge. This is the check unaided drafts skip most. Test: label each substantive claim as one of four, and treat it by its label:
1. Sourced (the material contains it, or the user gave it): write it as a plain statement with no hedge.
2. Derived from an assumption: the sentence making the claim also states the assumption.
3. The writer's judgment: label it as judgment and give its grounds; otherwise delete it.
4. A gap (the conclusion needs it and nobody has it): say so once, flatly, with no drama.

Skip: creative. Worth most in analysis, reports and decision email.

> Source notes: "Moved Tessel's job queue to Postgres. p95 enqueue latency 140 ms to 35 ms. Two on-call pages since, both config." An unlabelled draft writes `The move made the queue faster and more reliable.` A labelled draft writes `p95 enqueue latency fell from 140 ms to 35 ms.` (sourced), and for reliability, `Two pages since the move, both from config, which is too few weeks to judge reliability.` (gap, said once).

**Weakest facts** (SHORT). Unchecked facts with the highest risk. Test: pick the three shakiest among motives, quotes and near-quotes, anything resting on an unnamed authority, future events, public metrics, accounts of unseen system behaviour, dates, trend causes, feature labels and milestone names. In factual writing check every quote, metric, scheduled event and causal claim. Where a citation exists, confirm it backs this exact claim, not a neighbouring one. Skip: fiction. Fix: attribute, narrow or delete. For a future event, credit the plan and call it planned; drop the date when the source is stale or hedged.

**`hiding:cause-overreach`, `hiding:overclaim`.** Run both entries from `catalogue.md`.

**Fake precision.** Exactness added to dodge sounding generic: invented milestone names, made-up quotes, oddly exact unsourced numbers, narration of what a system or person was "really" doing inside. Test: could a reader observe it, and can the writer source it? Skip: facts the user supplied. Fix: a few checked facts over many guesses; describe the visible effect, not the hidden mechanism. A reader shrugs off a cliché but trusts a fabricated fact, so the fabrication does more harm.

**Faceless source.** Claims routed through unnamed experts, observers or studies. Test: is the source named, and does the claim stay inside what it supports? Fix: name it and stay inside it, or own the claim as judgment.

**`hiding:verb-as-noun`.** Run the entry from `catalogue.md`. Strictest in docs.

**`hiding:noun-pile`.** Run the entry from `catalogue.md`. Strictest in docs.

**`hiding:name-rotation`.** Run the entry from `catalogue.md`. Mandatory in docs.

**Late definition.** A term defined late, by mystique, or by circumlocution. Test: at first use, is there a flat one-sentence definition with "is" or "means" that also marks what the term excludes? Skip: the audience already shares the term. Fix: define it on first appearance; docs may link instead.

**Homemade term.** A name the piece coins for its own idea ("the X paradox") and then treats as established, so the label stands in for the argument. Test: does the term exist outside this text? The scanner notes two or more. Skip: established terms of art. Fix: describe the thing plainly, or make the argument. Media: blog, social.

**Hedge placement.** (a) A qualifier on every sentence; (b) a long text with no qualifier at all. Test: do hedges sit only on genuinely soft claims? Skip: docs, where a hedging procedure is a defective one. Fix: one hedge on the exact fragile claim, often late; firm claims stated plainly. Media: blog, social, email.

When it matters who acts, say who; in docs, always say which component does what.

### heard

**Loudest habit** (SHORT). One move repeated until its regularity is the most noticeable thing in the text. Test: name the move that repeats most; three or more uses, or dominance of two adjacent paragraphs, means rewrite some. Always check three or more consecutive sentences with the same first words, paragraphs opened by ordinal labels (a numbered list dressed as prose), and any sentence or paragraph that appears twice word for word (rewrite it, no judgment needed). Skip: docs and IM for the opening, ordinal and duplicate tests; verse for repeated openings. Fix: break the repeat where it dominates, never by random variation.

**Reflex shapes.** Automatic triplets inside sentences; sentences quietly doing list work; concede-then-assert rhythm; paragraphs ending by defining a type (`the kind of X where`); one punctuation trick in every paragraph; a neat claim atop each paragraph with tidy elaboration under it. Test: the same move in three places. Skip: list content in docs; deliberate triads in verse. Fix: break the shape. Trimming four items to three changes nothing if the sentence still lists.

**Overworked image.** One image, contrast or word family carrying the whole piece. Test: count the paragraphs it touches; five or more makes it a dead metaphor. Skip: each return changes the argument. Fix: bring it in, use it, leave it. Media: blog, social; lighter in fiction.

**Stock arc.** Retrospectives, criticism and features on autopilot: before, what changed, verdict; a topic per paragraph; a paragraph per milestone. Test: describe the shape in a handful of words. Skip: procedures, task pages, reference, news briefs, where a predictable shape reads clearest; or the user asked for that shape. Fix: choose a spine (one constraint that began to bite, one gap between what was promised and what arrived, one grievance that faded, one system that reshaped the rest) and an ordering idea (verdict first, one example, newest first, by theme, what-if, one viewpoint). Media: blog, long email.

**Filing headings.** Headings that are filing labels (Introduction, Background, Results). Test: could a skimmer act on each heading alone? Skip: reference docs with standard section names; creative. Fix: short statement headings in sentence case unless house style differs. Media: blog, docs task pages.

### flat

**Chopped thoughts** (SHORT). Closely linked thoughts cut into separate short sentences for a crisp look, losing the relation between them. Test: would a comma, conjunction, dependent clause, colon or semicolon state the link better? Skip: the break buys real emphasis; docs, which need one action per sentence. Fix: merge one pair; let a sentence pick up the previous thought and finish on the new one. Media: blog, social, email.

**All polish.** Every sentence buffed to the same shine; several paragraphs ending on a quotable line. Test: count quotable paragraph endings (one per piece is the allowance); find one sentence not trying to impress. Skip: docs, IM. Fix: demote the extra endings to plain statements and leave a sentence or two ordinary. Ordinary does not mean a planted typo or padding. Media: blog, social, email.

**Level certainty.** Every claim stated equally sure. Test: mark the surest and the shakiest claim; if they sound alike, fail. Skip: docs. Fix: let certainty track evidence. Media: blog, social, email.

**Presolved.** A piece of more than four paragraphs that goes claim to conclusion with no development. Test: point to one spot that pauses, turns back or picks up a particular detail beside the main path. Skip: docs, short pieces. Fix: one example or observed detail; a cumulative sentence (claim, then its reason or result) does it inside one sentence. Not a staged aside. Media: blog.

### elsewhere

**Generic reply** (SHORT). A reply that would fit any conversation on the subject. Test: does it refer to this person, this message, this thread? Skip: standalone pieces. Fix: tie it to what was said, by whom, and what is being answered. Media: IM, email, social replies, forums.

**Wrong format** (SHORT). Format, punctuation or amount of structure wrong for the medium: too much makes casual text feel templated, too little makes technical text hard to use. Test: compare with the medium rules below; register holds steady throughout. Skip: the user asked for a format. Fix: per the medium rules; web pages, docs and UI strings stay scannable and accessible.

**Stance** (SHORT). (a) A genre where readers expect a person with a view (a review, an opinion piece, a comment reply, a personal post) written with none. (b) A neutral genre (summary, docs, news) given attitude or first person to seem human. Test: (a) try to put the writer's position into a single sentence; failing that, the check fails. (b) any unrequested first person or evaluation fails. Skip: the user asked otherwise. Fix: add a view where it does work; remove it where the genre is neutral. Never manufacture a view the subject does not need.

**Typeset marks.** Curly quotes, one-character ellipses, arrows inside sentences, decorative emoji or tick bullets, and dashes as the default joint, in plain-text settings (chat, comments, casual markdown). Test: scanner typography FLAGs. Skip: typeset publication prose; notation (menu paths, state changes, diagrams); profile allows it; fiction dialogue. Fix: straight quotes; a comma, colon or full stop; the verb in place of the arrow. Media: IM, social, email, casual blog.

**Local references.** Idioms, in-jokes, pop-culture nods, ableist figures of speech and slang in text for a wide or international readership. Test: would a non-native reader or machine translation trip? Skip: the audience and medium invite it. Fix: literal wording; keep the "that", "who" and articles that make structure clear. Media: docs, public blog.

## Guards

Run these on every draft and every rewrite.

- **Fixed strings** (SHORT). Quotations, legal wording, numbers, dates, names, URLs, IDs, brand and product names, code, identifiers, commands and flags, paths, error messages, defined terms and frontmatter stay byte-identical, even when one holds a word this skill would normally cut (a product named after a buzzword, an error message with a clumsy verb, a passive legal clause). List each and diff it against the source. If one truly must change (a renamed flag), say so in the response. In legal, medical and security text, qualifiers and negations such as "roughly", "never" and "arguably" are content: keep them.
- **Conventions** (SHORT). Spelling variety, date and number styles, quote style, as SKILL.md sets out.
- **Structure stays.** Headings, numbered steps, lists, descriptive links, alt text and caveats stay. Reduce structure only when the medium asks for it.
- **No props** (SHORT). No typos, slang, inserted asides, arbitrary fragments, staged doubt or length quotas to break up a pattern. Variety comes from how the thoughts relate.
- **Single marks are not tells.** An apt word that sits on some list, neat paragraphs, "however", semicolons, dashes and skilled punctuation are not tells alone. What matters is repetition and mismatch.

## Medium rules

How each medium shapes a draft. The tells for each medium are in `media.md`.

**blog.** Keep headings; make filing labels into statements. Let paragraph sizes differ. Start on substance, never on what the article will do. End on something not yet said, or stop. No real example anywhere: ask the author for one; never invent one.

**social.** Stay inside the platform's hard length cap; shorter usually serves better. One to three hashtags inside the text, or none; never a pile at the end. No closing plea for comments or shares. Arrow chains become sentences. Write paragraphs of a few sentences, not one sentence per line. Emoji only where it carries meaning. Put the best point in the first two lines so the post still delivers if the reader stops there.

**email.** A subject line that names the content. One ask, made concrete (a named time, a yes-or-no question), placed first, with no background the recipient already has. Formality fits the relationship. No well-wishing opener, no flattery that cites nothing, no postscript that is the real pitch. One closing, one thank-you. As short as the purpose allows.

**IM.** A few sentences at most; longer means proposing email, a document, or a thread that opens with the summary. Ask or action first. No greeting, no closing, no apologetic preamble, no emoji to fake enthusiasm. A posted link gets one sentence on why, not a summary.

**docs.** Judged on whether the reader completes the task, on precision and on consistency; never on sounding like a person.
- A step is: optional condition first, then the action as an imperative, then what the reader should see so they know it worked.
- One action or one fact per sentence; split any holding two.
- A sentence that introduces a procedure adds context or is left out; it never echoes the heading.
- Give the positive instruction; a bare "don't" is not enough.
- One name per thing, every time. Give each technical term a definition the first time it appears, or a link to one; never swap it for a fuzzier everyday word.
- Name the actor where it matters. Keep noun groups short and let prepositions carry the relations.
- Matching paragraph shapes and even sentence lengths are correct in docs; leave them. Headings, numbered steps and lists are never removed for style.
- No hook opening, no rhetorical or provocative ending, no hedging inside procedures. Orientation text on a reference page is navigation, not self-summary.

**creative.** Form belongs to the author; never press an article shape onto a scene or a poem. Delete a closing line that interprets the work. Add no moral, summary or thesis. Leave unresolved what the piece leaves unresolved on purpose. Keep each character's way of speaking, deliberate ambiguity, fragments, repetition, cadence and uneven rhythm. Dashes stay in dialogue and verse where breaking off is the intended effect. Cut only wording that is lazy, evasive, inflated or borrowed. Memoir still allows no invented facts.

## Done

- Every SHORT check passes on a piece of about 150 words or less; every check passes on longer pieces.
- Over about 800 words, the long-form diagnostics pass.
- The scanner, run with the detected channel and the profile's allowances, shows no DEBRIS except intended gap markers, and every FLAG left was verified and either fixed or kept with a one-line reason.
- Every fixed string matches the source.
