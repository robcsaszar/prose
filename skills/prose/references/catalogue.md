# Catalogue of checks

Eight categories, each named for what the reader experiences. Each category gives one test. Each check under it gives what to look for, when to leave the text alone, and the direction of the fix. Checks run most-needed first.

## Contents

1. [How to use the checks](#how-to-use-the-checks)
2. [unread: nobody read this before sending it](#unread)
3. [sold: I am being sold to](#sold)
4. [steered: I am being told how to react](#steered)
5. [empty: nothing is being said](#empty)
6. [hiding: the writer is hiding](#hiding)
7. [heard: I have read this sentence before](#heard)
8. [flat: everything weighs the same](#flat)
9. [elsewhere: this was written for someone else](#elsewhere)
10. [Leave alone: general list](#leave-alone-general-list)

## How to use the checks

- Treat a trigger as a place to read, never as a verdict. Act when the passage fails its category's test. One hit is noise; several categories firing in one passage is the signal. The exception is `unread`: debris is wrong on sight.
- Read the trigger lists as samples. Each gives a few strong current examples; the shape it illustrates is the check. Where the scanner backs a check, its full list lives in `scripts/slop-scan.py`.
- Clean the words first, then check the shape. Word triggers date fast, because each model generation drops some and adopts others. Shape problems (a template outline, repeated recaps, even rhythm) survive a word-level cleanup, and one editing pass seldom fixes them.
- Fix what the reader experiences. Swapping a flagged word for a synonym keeps the problem and starts a new tic.
- Re-run the checks on every fix. Cutting filler tends to leave runs of tiny sentences; adding voice tends to sprinkle candour words.
- Never fabricate to complete a fix. SKILL.md's Facts and gaps section says what to do when a fix needs a fact you lack.
- The italic line under each check names the media it applies to. "Scanner" means `slop-scan.py` reports it under the check's id unless another id is named. Per-medium checks and suppressions are in `media.md`; traits to protect are in `keep.md`.

## unread

The reader trips over material that made sense only inside the session that produced the text: an assistant's greeting, a blank never filled, a tracking tag, a paragraph printed twice. It proves nobody read the piece through before sending it, and the reader starts doubting the parts that are fine.

**Test:** would someone who had read it once have left this in?

### `unread:chat-wrapper`

*All media. Scanner: `unread:chat-opener`, `unread:chat-closer` (DEBRIS); `unread:help-offer` (FLAG, for a closing offer of more help).*

Look for assistant-to-requester talk around the content: an eager acknowledgement on top, an offer to expand, shorten or reformat at the bottom, a lead-in announcing the revised draft. The scanner's list includes:

```text
Certainly! · I hope this helps · Would you like me to expand
```

Praise for the question belongs to `elsewhere:flattery`.

Leave: a real request in email or im that names the ask and a date ("tell me by Friday which room you want"); quoted transcripts; a guide that discusses these phrases.

Fix: delete the wrapper. Start at the first content sentence and stop at the last useful one.

### `unread:session-scraps`

*All media.*

Look for drafting scaffolding that survived: labels meant for the drafter, notes to self, stage tags, a line reporting that the brief was obeyed ("kept it short and avoided dashes, as asked"), and pointers to things never on the page. Triggers: `as instructed`, `as mentioned above` (with nothing above), `CTA:`, `Hook:`, `per your request`.

Leave: real templates; confirmation of a consequential action the reader must know about; cross-references to named sections; admonition labels the doc system renders (`Note:`, `Warning:`).

Fix: delete. If a back-reference is needed, name its target.

### `unread:placeholder`

*All media. Scanner (DEBRIS).*

Look for slots never filled. The scanner's list includes:

```text
20XX-XX-XX · [ADD: …] · [Insert …]
```

Also look for upper-case slot names such as `PASTE_…_HERE`. The gap marker counts as a placeholder on purpose: text with an open gap is unfinished.

Leave: template files and form letters meant for filling; placeholder syntax shown inside code.

Fix: put in the real value or drop the sentence. Never make up the value.

### `unread:citation-debris`

*All media. Scanner (DEBRIS).*

Look for tool markup inside links or prose. The scanner's list includes:

```text
oaicite · turn0search3 · utm_source=openai
```

Also look for a chat interface's `↩` back-arrow beside footnotes.

Leave: code or text that discusses these strings. A tracking parameter shows that a tool found the link, not that a tool wrote the prose: strip it and accuse no one.

Fix: strip the token, then verify the claim it was attached to.

### `unread:cutoff`

*All media. Scanner (DEBRIS). Mostly older-model output.*

Look for the writer mentioning its training, its knowledge date or being a model, or declining and offering something adjacent:

```text
as an AI language model · as of my last knowledge update · based on my training data
```

Leave: writing about models; quoted model output.

Fix: delete. If currency matters, give a real as-of date for the facts.

### `unread:search-residue`

*All media. Scanner (DEBRIS).*

Look for remarks about the retrieval step instead of the subject, saying what the results or supplied files did or did not contain. The scanner's list includes:

```text
based on the documents provided · in the provided sources
```

Leave: a methods note the reader needs (which archive was searched, for what).

Fix: delete. State the fact, or state plainly that the record is silent. If the remark goes on to guess at the missing facts, apply `hiding:gap-guess` too.

### `unread:bad-reference`

*Blog, docs, report emails.*

Look for references that fail when checked: dead links with no archive copy, identifiers that resolve to unrelated works, book citations with no page, real sources that do not contain the claim, quotes nobody can trace. Spot-check two or three. Several dead links in a new piece is a strong sign; an ISBN that fails its checksum is near-certain.

Leave: paywalled or library-only sources; ordinary link rot in old pages; URLs mangled in a paste.

Fix: replace the reference with a source you checked, or remove the claim. Never patch one guess with another.

### `unread:duplicate-block`

*Blog, social, email, creative. Scanner (suppressed in docs and im).*

Look for a paragraph of 15 or more words, or a sentence of 12 or more, appearing twice word for word.

Leave: runbook cautions repeated at each step; reference definitions repeated for readers arriving mid-page; refrains in verse; quotations.

Fix: keep the copy that does work and delete the other.

### `unread:mixed-quotes`

*All media. Scanner. Weak alone.*

Look for curly and straight quote marks in one text, a sign of pasting between tools.

Leave: apostrophes in code; quotations kept exactly; a single stray curl. Curly quotes alone mean nothing, since many editors curl by default.

Fix: one style per target. Never touch quotation contents or code.

### `unread:raw-markup`

*Email, social, im, web forms.*

Look for markup the target will not render: double asterisks, line-initial `#` headings, fences around prose, `---` dividers, `[text](url)` links in a plain-text field.

Leave: targets that render markdown; technical docs.

Fix: the target's own formatting, or plain text.

### `unread:truncated`

*All media. Rare in current output.*

Look for a last line that stops mid-sentence or mid-list: no end punctuation, and not a heading or list item.

Leave: deliberate fragments; a person's truncated paste.

Fix: finish it, or cut back to the last complete point.

## sold

The reader feels pitched to. Praise and scale words arrive before the facts, every subject is a landmark, and importance is proven by pointing at coverage. Readers discount claims they cannot check, and the discount spreads to the true claims beside them. Open brochure tone is rare in current output unless a brief asks for marketing. Significance framing and unevidenced claims are common.

**Test:** delete the praise word. Is the claim still there, and is its evidence on the page?

### `sold:bare-claim`

*All media.*

This is the half of the test a rewrite most often skips. Look for claims that survive once the praise words are gone but have nothing on the page behind them: "teams collaborate more easily", "the process is simpler", "customers love it". A careful-sounding rewrite keeps these in flattened, quieter form, and the reader still has nothing to check.

Leave: a claim whose evidence sits in the same or the next sentence; a claim the reader can verify by trying the thing; an opinion marked as the writer's.

Fix: lead with the fact or number and let it carry the claim; the claim can often go. If no evidence exists, cut the claim and ask the author for the evidence; an `[ADD: …]` goes in only where SKILL.md's Facts and gaps allows one. Never supply the evidence yourself. Where the evidence exists but comes late, see `flat:buried-fact`.

```text
Before: The Tidewell scheduler makes booking far easier for clinic staff. A booking takes 3 clicks instead of 11.
After:  A booking in Tidewell takes 3 clicks instead of 11.
```

### `sold:milestone`

*All media; heaviest in reference-style docs and blog. Scanner.*

Look for a plain fact followed by a second clause about what it means for history, a field or a wider trend. The shape (fact, then meaning clause) is the tell; the words vary. The scanner's list includes `cannot be overstated`, `indelible mark` and `plays a pivotal role`. Read for the shape beyond the list: `marks a shift`, `part of a broader`, `setting the stage for`.

Leave: a significance claim with its evidence (who judged it, what changed after); history where the turning point is the documented subject.

Fix: cut the meaning clause and keep the fact. If the importance is real, show it as a consequence: an event or a number.

### `sold:credit-parade`

*Blog, docs (bios, reference), social. Scanner: `sold:credit-parade`.*

Look for importance proven by where the subject was mentioned: the outlets that covered it, the lists that include it, its following online. The sources become the topic, often in a recognition section. Triggers: `as seen in`, `Awards and recognition` (as a heading), `featured in`, `is listed in`, `profiled by`. Three or more outlet names in a row with no claim attached to any is the strongest form.

Leave: a bio or press kit where credits are the content; one named source with what it said; audience figures that bear on the reader's choice.

Fix: keep one outlet and what it actually said. Cut the rest.

### `sold:promo`

*All media. Scanner.*

Look for travel-guide or press-release adjectives on neutral subjects. The scanner's list includes `boasts a`, `hidden gem` and `nestled in`.

Leave: copy the reader knows is a pitch (still prefer specifics); quoted reviews; "state of the art" meaning a field's current best in a technical survey.

Fix: replace each adjective with what the reader would see, use or pay.

### `sold:hype`

*All media. Scanner.*

Look for change words with no change named. The scanner's list includes `game-changing`, `revolutionize` and `to the next level`; also read for `supercharge` and `transformative`.

Leave: technical senses (a paradigm in philosophy of science); quotations.

Fix: name what changed, for whom, by how much.

### `sold:booster`

*All media.*

Look for importance words sprinkled without evidence: `crucial`, `incredibly`, `massive`, `truly`, `vital`. A paragraph holding a pair of them deserves a second look.

Leave: technical senses (critical section, statistically significant, essential amino acid); an intensifier that is literally true (see `keep.md`).

Fix: delete the word and reread. If meaning left with it, give the measure.

### `sold:scale-up`

*Blog, social, email. Scanner.*

Look for a modest subject inflated to the future of an industry, a decade, everything. The scanner's list includes `changes everything`, `define the next era` and `fundamentally reshape`; also read for `will never be the same`.

Leave: a subject that really is large and is argued as such.

Fix: state the real scope: who, how often, how much.

### `sold:imagine`

*Blog, social, email. Scanner (suppressed in creative).*

Look for an opening scene in which the thesis has already come true. Accepting the scene feels like accepting the thesis, though nothing was argued. The scanner's list includes `Imagine a future` and `Picture this`.

Leave: fiction; labelled design fiction; a thought experiment the text then tests.

Fix: report what exists today, or what was built and what it cost.

### `sold:ceremony`

*All media.*

Look for a frame that promises depth or authority before an ordinary claim: `at its core`, `Fundamentally,` (opening a sentence), `in reality,`, `the deeper issue`, `underneath it all`.

Leave: literal senses; a claim the text then goes on to deepen.

Fix: remove the frame. The claim stands without it.

### `sold:self-vouch`

*Blog, social.*

Look for the text vouching for its own completeness or quality: `bookmark this`, `everything you need to know`, `look no further`, `no fluff`, `the only guide you'll need`.

Leave: product or book titles; irony.

Fix: say what the reader can do after reading.

### `sold:verdict-line`

*Social, blog.*

Look for a standalone evaluative line with no content in it: `Game changer.`, `Massive.`, `This is huge.`, or any paragraph of four words or fewer that is only a judgment.

Leave: dialogue; a short line that carries a fact.

Fix: delete the line, or put the claim it gestures at in its place.

### `sold:exclaim`

*Email, social, blog, docs.*

Look for exclamation marks on routine statements: more than one per paragraph of non-dialogue prose.

Leave: im and personal messages; dialogue; one earned mark.

Fix: periods. Let the content carry the energy.

## steered

The reader is told what to feel or conclude before the facts arrive, or in place of them. A teaser promises a secret, a lesson is pinned to a story that already made its point, the writer declares the matter obvious. People resist being managed: they argue with the frame and stop weighing the content.

**Test:** do the facts produce the reaction, or does the text announce it?

### `steered:drumroll`

*All media; heaviest in social and blog. Scanner (suppressed in creative).*

Look for a teaser before an ordinary fact. The scanner's list includes `Here's the kicker`, `Plot twist:` and `what nobody tells you`. Also look for a short phrase, a colon and a reveal (`The fix: …`) used twice or more in one text.

Leave: a real reveal in narrative. A counter-intuitive finding with its evidence keeps the finding; cut its teaser anyway.

Fix: open on the fact. An interesting fact needs no announcement, and a dull one is made worse by one.

### `steered:lesson-tag`

*All media; worst in creative.*

A capable model cuts the obvious moral and keeps the subtler one, so read every paragraph ending and the last line of the piece. Look for a story, example or number followed by the lesson it already showed, and paragraphs that close on their own meaning. Strike the closing sentence and reread: if no fact went with it, it was a tag. Starters: `That's the power of`, `The lesson?`, `The takeaway:`, `This is what … looks like`, `Ultimately, this reminds us`. The commonest survivor is the balanced verdict close, a last line weighing cost against benefit (`it wasn't easy, but it was worth it`) in a piece that never itemised either.

Leave: a consequence the reader could not infer; an argument that owes an explicit conclusion; teaching text that names the rule after the example.

Fix: stop at the last piece of evidence. Do not write a replacement moral. If the costs belong in the piece, name them as facts in the body.

```text
Before: Mara's team shipped the Orrin redesign two weeks late and lost one contract over it. Every setback, in the end, teaches patience.
After:  Mara's team shipped the Orrin redesign two weeks late and lost one contract over it.
```

### `steered:self-answer`

*All media. Scanner (suppressed in creative).*

Look for a question no one asked, answered at once. The scanner matches a short phrase led by a word such as "The" or "My", a question mark, then a capitalised answer: `My advice?`, `The catch?`. Also read for `Sound familiar?` and `Why? Because`.

Leave: a question the next paragraphs explore; FAQ entries; questions readers really ask; dialogue.

Fix: make the statement, with the answer folded in.

### `steered:stage-direction`

*Social, blog, email. Scanner: `steered:stage-direction`.*

Look for instructions on how to receive a line: `Make no mistake`, `Sit with that`, `Full stop.`, `That's not a typo`, `Let that sink in`.

Leave: dialogue; "full stop" naming the punctuation mark; quotation.

Fix: delete. A line that needs a second reading needs rewriting.

### `steered:said-obvious`

*All media. Scanner: `steered:said-obvious`; the reveal half prints as `steered:unveil` (suppressed in creative).*

Look for the text calling the answer simple, clear or settled exactly where the evidence should be. The scanner's list includes `History is clear`, `the answer is simple` and `the hard truth`. The reveal half sweeps aside earlier points to unveil one, as in `The real story is`.

Leave: a conclusion stated after its evidence is on the page.

Fix: show the evidence and drop the verdict about clarity.

### `steered:candid-pose`

*Blog, social, email. Scanner (suppressed in creative).*

Look for a theatrical aside before a plain point. The scanner's list includes `Here's the thing` and `Let's be honest`; also read for `Honestly?`, `Look,` and `Real talk` at the start of a sentence.

Leave: "honestly" or "look" mid-sentence in casual writing; dialogue; im.

Fix: say the point.

### `steered:cheap-confession`

*Social, blog, email.*

Look for a confession with no price attached: a bias owned in general terms, expertise disclaimed just before a confident claim, transparency announced. Triggers: `Confession:`, `Full disclosure`, `I'll admit`, `I'm no expert, but`, `To be completely transparent`. Ask whether the admission exposes the writer to any cost or criticism.

Leave: an admission naming a decision, date, number or cost; a required conflict-of-interest note; a real self-correction (see `keep.md`).

Fix: remove it, or turn it into the specific event and what it cost.

### `steered:maxim`

*All media. Scanner: `steered:punch-close` for the paragraph-ending count (suppressed in docs, im, creative).*

Look for an ordinary claim recast as a maxim (`becomes a trap`, `is a tax on`, `is the currency of`, `is the new`), and for paragraph after paragraph ending on a quotable line. The scanner counts three or more paragraphs ending on a sentence of seven words or fewer with no comma.

Leave: one earned closing line per piece; quoted proverbs; verse.

Fix: state the concrete, testable claim the maxim points at. Demote the extra closers to plain sentences or cut them.

### `steered:twin-clip`

*Blog, social, email.*

Look for paired fragments used for drama: a sentence made of two fragments of three words or fewer (`One codebase, one team.`), twice or more in a text.

Leave: headlines, taglines and UI labels where the medium wants them; dialogue.

Fix: one full sentence that carries the fact.

### `steered:combat-verb`

*Blog, social. Scanner.*

Look for evidence that fights a claim. The scanner's list includes `demolishes`, `eviscerates` and `quietly kills`.

Leave: literal senses; sport and war reporting.

Fix: contradicts, weakens, does not support.

### `steered:reaction-label`

*All media.*

Look for the writer naming the reaction the reader should have instead of showing its cause: `Crucially,`, `Interestingly,`, `Notably,`, `Surprisingly,` at the start of a sentence, or `worth your time` anywhere.

Leave: a label with its reason in the same sentence; a single use in a long text.

Fix: delete the label and show the surprising thing.

### `steered:reassurance`

*Blog, social.*

Look for comfort nobody asked for: `And that's okay`, `and that's perfectly fine`, `you're not alone`.

Leave: support content where comfort is the purpose; personal messages.

Fix: cut.

### `steered:stock-sensation`

*All media; most in creative and personal essay.*

Look for feeling rendered as generic body sensation in place of what happened and what it changed: `heart sank`, `knot in her stomach`, `punch to the gut`, `stomach dropped`.

Leave: specific, unusual physical detail; fiction where the sensation belongs to that character.

Fix: state the event and the damage it did.

## empty

The reader finishes a sentence no better informed than before it: preambles, links that link nothing, closings that repeat, analysis clauses restating the fact just given. They start skimming, and skimmers miss the one sentence that counted.

**Test:** what would the reader lose if this sentence went?

### `empty:ing-tail`

*All media; worst in reference-style docs. Scanner: `empty:ing-tail`.*

Look for an -ing clause hung on the end of a factual sentence, claiming meaning or effect for it: `, fostering`, `, highlighting`, `, paving the way`, `, showcasing`, `, underscoring`. In a text of eight or more sentences, a quarter or more ending this way is a pattern even when each one looks fine alone.

Leave: an -ing clause stating a real result or a simultaneous action ("she left the meeting, taking the minutes with her"); an interpretation credited to a named critic.

Fix: delete the clause. An interpretation worth keeping gets its own sentence and a source.

```text
Before: Pellar opened a second depot in March, underscoring its commitment to rural customers.
After:  Pellar opened a second depot in March.
```

### `empty:windup`

*All media. Scanner.*

Look for an opening clause that fits any text, or a hype sentence ahead of the real detail. The scanner's list includes `In the realm of`, `In today's world` and `When it comes to`; also read for `Gone are the days` and `Now more than ever`.

Leave: literal uses ("in today's paper"); spoken transcripts.

Fix: start at the first sentence with content.

### `empty:noting`

*All media. Scanner.*

Look for a frame announcing that what follows deserves attention. The scanner's list includes `It is important to note` and `It's worth noting`; also read for `Bear in mind`.

Leave: safety-critical text, though the doc system's warning block does the job better.

Fix: delete the frame.

### `empty:connective`

*All media. Scanner, for the sentence-initial forms.*

Look for sentences and paragraphs advancing by link words instead of content. The scanner's list is `Additionally,`, `Furthermore,` and `Moreover,` at the start of a sentence. Also look for three or more consecutive paragraphs opening on a link word or signpost.

Leave: one in isolation; academic genres; "however" and "consequently" in general.

Fix: delete the word and see if the logic holds. If it does not, name the relation: because, so, but.

### `empty:recap`

*All media. Scanner.*

Look for an ending that lists what was covered. The scanner's list includes `In conclusion`, `Overall,` (opening a line) and `To recap`.

Leave: abstracts, executive summaries, a summary heading a long document, academic convention.

Fix: end on the last new point, the next step, or an open question the piece earned.

### `empty:nested-recap`

*Blog, docs, long email.*

A shape problem that survives word cleanup. Look for the document previewing itself, each section previewing and recapping itself, and paragraphs ending by restating their first line. Check whether the intro's content words come back as the heads of body paragraphs and again in the last paragraph, and whether the headings restate the intro's outline.

Leave: reference pages, specs and long documents read out of order; one summary in a long report.

Fix: summarise once, at one level. Sections start on substance and stop on their last piece of evidence.

### `empty:announce`

*All media. Scanner (suppressed in creative).*

Look for the text narrating its next move instead of making it. The scanner's list includes `Let's dive in` and `Without further ado`; also read for `In this article, we` and `Let's unpack`.

Leave: navigation that tells a long-document reader where things are; an agenda slide.

Fix: delete and begin.

### `empty:hopeful-close`

*All media. Scanner.*

Look for a closing line of generic optimism or endless change. The scanner's list includes `Exciting times ahead` and `The future looks bright`; also read for `Only time will tell` and `remains to be seen`.

Leave: a forecast with a date, a number or a named plan.

Fix: the next real event or plan, or nothing.

### `empty:unnamed-stakes`

*All media.*

Look for a sentence asserting that something is significant, structural or real without naming it: `The implications are significant`, `The reasons are structural`, `The stakes are high`, or an abstract noun closing a sentence with `is real.`

Leave: a case where the next clause names the thing; merge the two.

Fix: name the implication.

### `empty:inventory`

*Blog, narrative docs, report emails.*

Look for paragraphs that list features, milestones or categories with no consequence, or where each paragraph is a labelled box (background, mechanism, impact, response) that leans on no other. Ask whether the paragraphs could be shuffled with nothing breaking, and whether any sentence states a consequence.

Leave: reference tables, changelogs, specs, glossaries.

Fix: follow a single change through to what it caused. Build paragraphs so each needs the one before it.

### `empty:span`

*All media. Scanner.*

Look for from-X-to-Y pairs that form no scale, often stacked, and for pairs of audiences standing in for "everyone". The scanner's list includes `from beginners to experts` and `from startups to enterprises`; also read for `whether you're a`, and for two `from … to …` pairs in one sentence.

Leave: real ranges on a scale (sizes, years); an audience split the text then serves separately.

Fix: list the real items, or say who it is for.

### `empty:name-parade`

*Blog, social.*

Look for a run of famous companies, eras or cases, each name doing rhetorical work and none examined: three or more consecutive same-shape sentences, each led by a different proper noun.

Leave: a survey that analyses each case.

Fix: one case in detail: what happened, when, who gained.

### `empty:restate`

*All media.*

Look for a point made twice with the second pass labelled: `In other words`, `Put simply`, `Simply put`, `To put it another way`, `What I mean is`.

Leave: a restatement that adds precision; teaching material for novices.

Fix: repair the first phrasing and drop the second.

### `empty:virtue-tail`

*Docs (commit messages, pull requests, code comments), email.*

Look for a generic benefit sentence after a technical choice: `improves readability`, `more maintainable`, `This avoids unnecessary`, `This keeps the change`.

Leave: a tail naming a concrete failure prevented or a measured gain.

Fix: delete it, or name that gain.

### `empty:no-how`

*Blog, social, docs.*

Look for advice pitched at "be strategic", "optimize", "stay consistent", with no action, amount or order.

Leave: a principle followed by its steps.

Fix: what to do, how much, when.

### `empty:wordy`

*All media. Scanner.* Long forms from the scanner's list, such as `due to the fact that` and `has the ability to`, are style, not a machine tell; people write them all the time. Shorten where it helps the sentence.

## hiding

The reader cannot tell who acted, who is making the claim, or how sure anyone is. Sources turn into "experts", one review into "reviewers", sequence into cause. Actors vanish behind passives and abstract subjects, and a coined term stands where an argument should be. Careful readers suspect evasion even when the writer was only vague.

**Test:** who did it, who says so, and how sure are they?

### `hiding:overclaim`

*All media.*

Rewrites produce this while tightening sentences, so compare each claim in a rewrite with the sentence it came from. Look for a claim stronger than the fact it rests on: an unchanged interface reported as "nothing will break", one customer's result reported as what "customers see", a target reported as an outcome, a plan reported as a promise. Ask what exactly the source fact guarantees.

Leave: a claim matched to its evidence; a promise the writer is entitled to make.

Fix: state what the fact supports and stop there. If the stronger claim is true, the writer has to supply the evidence for it.

```text
Fact:   The plugin interface is unchanged in Quillo 3.
Before: Upgrading to Quillo 3 won't break anything.
After:  Quillo 3 keeps the plugin interface unchanged.
```

### `hiding:unnamed-source`

*All media. Scanner.*

Look for views credited to unnamed experts, critics, observers, studies or reports. The scanner's list includes `Experts argue`, `Studies show` and `widely regarded as`.

Leave: the source named nearby; "research by X shows"; "our research"; a summary of a cited review.

Fix: name the source and its actual claim, or remove the sentence.

### `hiding:source-count`

*Blog, docs, email.*

Look for a plural backed by one or two citations: "reviewers" for one review, "wide coverage" for two articles, a `such as` implying more examples than exist, a passing mention upgraded to "featured". Count the citations against the claimed plural.

Leave: plurals backed by plural citations.

Fix: give the true count and the names.

### `hiding:actorless`

*All media. Scanner: `hiding:actorless`.*

Look for nobody doing anything: errors happen, decisions appear, culture moves, figures talk; or a detached narrator observing from nowhere and generalising about people. Triggers: `it was decided`, `mistakes were made`, `paints a clear picture`, `speaks for itself`.

Leave: the passive where nobody knows or cares who acted, or where the thing acted on is the subject (methods sections, docs); ordinary mechanism verbs for software ("the linter rejects the commit"); UI labels.

Fix: name the person or system acting. If none fits and the genre allows, use "you".

### `hiding:qualifier-heap`

*All media.*

Look for two or three softeners piled onto one statement: `could possibly`, `could potentially`, `It could be argued`, `might possibly`, `One might argue`, or two hedge words within five words.

Leave: one hedge on a soft claim (see `keep.md`); scope words in legal, medical, safety and scientific text.

Fix: one hedge, at the right strength, on the claim that is uncertain.

### `hiding:cause-overreach`

*All media.*

Look for a verb claiming cause where the evidence shows order or correlation: `caused`, `drove`, `led directly to`, `made clear that`, `proved that`. Rewrites strengthen these by accident, turning "after X, Y rose" into "X drove Y".

Leave: causal claims the cited evidence supports.

Fix: "was followed by", "coincided with", or give the causal evidence. An outcome nobody measured (trust, morale, confidence) cannot be said to have moved.

### `hiding:fuzzy-relation`

*Docs, blog.*

Look for a relation blurred into `associated with`, `connected to`, `in connection with` or `was involved in` when the role or event is known. Three or more per text is worth a read.

Leave: a statistical association reported as found; a source that says no more.

Fix: state the relation: worked at, taught, founded.

### `hiding:reading-orders`

*Docs, blog. A recent tell. Scanner: `hiding:reading-orders`.*

Look for unprompted instructions on how to read a source or claim: take it as one kind of thing and not another, it falls short of proving something, keep it apart from a neighbouring topic. Triggers: `does not by itself establish`, `rather than as`, `should be distinguished from`, `should be treated as`, `should not be confused with`.

Leave: scope statements that carry meaning in science and law; disambiguation the reader needs.

Fix: report what the source says and drop the reading instructions.

### `hiding:gap-guess`

*Docs, blog.*

Look for missing information announced and then guessed at, sometimes with a motive inferred from silence: `keeps a low profile`, `little is publicly known`, `not widely documented`, `While specific details are`.

Leave: an honest note that the record is silent, where that changes the reading.

Fix: say the sources are silent, or omit the point. Infer nothing from absence.

### `hiding:coined-term`

*Blog, docs, email. Scanner (suppressed in creative).*

Look for a domain word joined to a problem noun and then used as if readers knew the term, so the label stands in for the analysis. The scanner's list of problem nouns includes `creep`, `paradox` and `trap`; it fires on two or more distinct coinages in a text.

Leave: established terms (the scanner keeps an allow list); a coinage defined at first use and used consistently after.

Fix: describe the mechanism in a sentence.

### `hiding:verb-as-noun`

*All media; docs and email most. Scanner.*

Look for the action buried in a noun behind an empty verb. The scanner's list includes `conduct an analysis`, `make a determination` and `take into consideration`.

Leave: set phrases in legal or procedural register; `make a decision` in speech; a defined term or a real object (a legal determination as a document).

Fix: use the verb, and put whoever acts before it.

### `hiding:noun-pile`

*Docs, email, blog. Scanner (suppressed in creative).*

Look for a chain of four nouns or more with no prepositions between them, so the reader has to work out how they relate.

Leave: established compounds and product names; official long names (spell out at first use, abbreviate after); headings; code.

Fix: unpack the run with prepositions or a verb.

### `hiding:name-rotation`

*All media; most damaging in docs.*

Look for one thing renamed in each sentence (the cache, the store, the layer), so the reader wonders whether these are different things.

Leave: literary variation where the referent is obvious. Writers taught to avoid repetition, as several language traditions teach, do this too, so it says nothing about who wrote the text.

Fix: pick the right word and repeat it. Where the field uses two names, give both once, then commit to one.

### `hiding:caveat-pile`

*Email, im, docs.*

Look for an answer smothered by exceptions and branches the reader never raised; the caveats protect the writer. Four or more clauses built on `depending on`, `in some cases` or `unless` after the answer is worth a read.

Leave: a caveat that would change what the reader does; legal and safety text.

Fix: give the answer and only the caveat that changes the decision. Move the rest to a note or cut it.

### `hiding:invented-detail`

*All media.*

Look for names, figures, anecdotes or quotes that look concrete but have no source, often a first-person story or a composite persona. Ask the writer; do not guess.

Leave: labelled hypotheticals; fiction.

Fix: use a case that can be checked, or cut the detail and ask the writer for a real one; an `[ADD: …]` goes in only where SKILL.md's Facts and gaps allows one.

## heard

The reader recognises the sentence. They have met this contrast, this list of three, this word, this opening in countless other texts, and once they recognise it, the piece reads as generated whatever it says.

**Test:** could it appear unchanged in a thousand other texts?

### `heard:contrast`

*All media. Scanner (suppressed in creative).*

Look for a claim that arrives only after the text denies something nobody asserted. The scanner catches the common shapes, such as `It's not … it's` and `not just … but`. A model that avoids those tends to produce variants the scanner misses, so read for them: `isn't the problem`, `rather than simply`, `The question isn't`, `less X, more Y`, a clipped negation tacked onto the end, a dash followed by a dismissal.

Leave: correcting a belief the reader really holds; contrasts where both halves inform; imperative corrections ("use the CLI, not the web form"); numeric corrections; safety and legal negations; dialogue.

Fix: say what is true and leave the denied alternative out.

### `heard:negation-run`

*All media. Scanner (suppressed in creative).*

Look for a series of refusals ruling out options nobody offered before the answer arrives. The scanner matches consecutive sentences that open on "Not", and paired negated adverbs such as `not quickly, not cheaply`. Also read for a list of refusals that ends on "just" and then the answer.

Leave: verse; dialogue; an exclusions list in a spec.

Fix: state the survivor with its evidence.

### `heard:vocab`

*All media. Scanner.*

Look for clusters of words models overuse as all-purpose polish. Match the literal word only; synonyms are not suspect. Three or more distinct list words within 300 words count; a single hit does not. The scanner's list holds the earlier-generation core, such as `delve`, `interplay` and `tapestry`. Read for these too, by generation:

- Earlier (2023-24): `beacon`, `myriad`, `pivotal`, `realm`, `vibrant`.
- Middle (2024-25): `enhance`, `leverage` (verb), `navigate` (figurative), `robust`, `showcase`.
- Recent (2025-26), lower confidence, so treat them as watch words: `genuinely`, `matters` (as a closing word), `prioritize`, `the gap` (with no statement of between what), `wedge` (figurative).

Some models also lean on scientific-sounding words such as `causal` and `empirical` outside science.

Leave: the precise term ("robust statistics", "landscape painting", "critical section", the underscore character); a single hit; a writer's settled vocabulary.

Fix: the plain word, or the fact itself. A near-synonym only starts a new tic.

### `heard:is-dodge`

*All media. Scanner.*

Look for a dressed-up verb where `is` or `has` would say the same, and for a definition that opens with "refers to". The scanner's list includes `boasts`, `refers to the` and `serves as`.

Leave: a temporary role ("acting chair this week"); a service ("the line serves the airport"); a glossary entry about a word.

Fix: is, are, has.

### `heard:threes`

*All media.*

Look for lists that land on three by reflex, mostly abstract nouns or adjectives; three-sentence "it's about" runs; the same three-beat in every paragraph. Three or more `A, B, and C` lists of single words or short phrases within 200 words is worth a read.

Leave: three real items with distinct content; a count that is a fact.

Fix: keep the items that carry distinct information and let the count be whatever it is.

### `heard:seesaw`

*All media.*

Look for repeated A-does-this, B-does-that sentences, template balance (`is not without its challenges`, `On one hand`, `remains a challenge`), and both-sides filler that never lands.

Leave: a single instance; reporting that owes the reader both sides; a tradeoff stated in concrete terms.

Fix: name the tradeoff in specifics, or take a side.

### `heard:stock-hook`

*All media. Scanner (suppressed in creative).*

Look for the phrases that moved in once older tells were removed and are tells themselves. The scanner's list includes `Here's what that means` and `The part that got me`; also read for `Here's why that matters` and `That's the whole game`.

Leave: one honest use; dialogue.

Fix: usually delete the frame. A fresher frame repeats the problem.

### `heard:substitute-tic`

*All media.*

Look across several texts from the same writer or model for a replacement phrase that keeps recurring; repetition turns it into a marker of its own. Keep a running list for that writer.

Leave: a signature phrase the writer chooses.

Fix: delete the frame. Do not rotate synonyms.

### `heard:scale-adverb`

*All media. Scanner.*

Look for an adverb on a verb of change, so a routine change sounds historic. The scanner matches pairs such as `quietly reshaping` and `radically transforms`. "Quietly" also hints that the writer spotted what others missed.

Leave: ordinary adverbs ("spoke quietly", "deeply nested"); hedging adverbs on soft claims.

Fix: state the change with a measure.

### `heard:em-dash`

*All media; dialogue in creative exempt. Scanner (suppressed in creative).*

Look for em or en dashes (`—`, `–`, ` -- `) doing the work of commas, colons and parentheses throughout, often spaced, often before a reveal or a dismissal. Density is the signal: two or more in a paragraph, or more than about one per 150 words. Some models suppress dashes and others still overuse them, so neither their absence nor a single dash proves anything.

Leave: numeric ranges; interrupted dialogue and verse; a voice profile that uses dashes; quotations.

Fix: period, comma, colon, parentheses, or recast. One may stay where nothing else does its job and the voice allows it.

### `heard:opener-run`

*Blog, social, email. Scanner (suppressed in docs, im, creative).*

Look for three or more consecutive sentences that share their first two words and gain nothing by it.

Leave: deliberate cadence used once; verse; procedures.

Fix: merge them, or lead each with its verb.

### `heard:fragment-run`

*Blog, social, email.*

Look for three or more consecutive sentences of four words or fewer used as punchlines, outside dialogue and lists. Trimming filler often produces exactly this, so check after every cut.

Leave: one emphatic short sentence; dialogue; chat; angry reviews; a writer's established rhythm.

Fix: join them into one sentence that states how the parts connect.

### `heard:ordinal-paras`

*Blog, email. Scanner (suppressed in docs, im).*

Look for paragraphs opening `The first X is…`, then `The second X is…`, or `Firstly`, `Secondly`, `Thirdly`: a list dressed as prose, with paragraphs that could be shuffled.

Leave: ordinary ordinals ("the first time"); real sequences; numbered lists.

Fix: a real list, or paragraphs that depend on each other.

### `heard:numbered-promise`

*Blog, social.*

Look for a count that announces a framework before the content: `Here are the`, `key takeaways`, `lessons I learned`, `There are three`, `three pillars`. Framework nouns (buckets, levers, pillars, tenets) do the same job.

Leave: a count that marks a closed set ("exactly two supported modes").

Fix: present the items and drop the count frame.

### `heard:any-opener`

*Blog, social, email.*

Look for an opening that could start any piece on the topic: an abstract diagnosis, a belief-then-counter setup, a question about the reader's experience. Triggers: `Chances are`, `Ever wondered`, `Have you ever wondered`, `Most people think`, `We've all been there`.

Leave: a specific opening that happens to start with a common phrase and then delivers data.

Fix: open on a specific event, number, or claim only this writer could make.

### `heard:stock-heading`

*Blog, docs.*

Look for content-marketing heading templates: `A closer look`, `Final thoughts`, `The bottom line`, `Under the hood`, `Why it matters`.

Leave: headings that name their content; a publication's house style.

Fix: a heading that states the section's point or names what is in it.

### `heard:outlook-section`

*Docs, blog. Scanner.*

Look for a closing section on challenges and outlook that opens with a concession and ends on vague optimism. The scanner's list is `Challenges and Future` and `Despite these challenges`; also read for a heading `Looking ahead`.

Leave: a real risk section with named problems, owners and actions.

Fix: name the problem, when it arose, and who is acting on it.

### `heard:mold`

*Blog, social, email.*

A shape problem that survives word cleanup. Look for a piece poured into a mold regardless of its content (hook, numbered evidence, turn, one qualifier, closing question), or every paragraph making the same three moves: topic sentence, elaboration, takeaway. To check, string together each paragraph's first sentence: if the result reads as a clean précis, the outline is machine-shaped. Also check whether every paragraph makes the same moves in the same order.

Leave: specs, runbooks, executive summaries, news written top-down, abstracts.

Fix: begin some section inside an idea, with a particular or a counterpoint; merge or reorder sections; let length follow importance.

### `heard:stock-metaphor`

*All media.*

Look for worn images and set phrases standing in for a literal statement, and for stacked or mixed images: `double-edged sword`, `move the needle`, `north star`, `sheds light on`, `the fabric of`.

Leave: literal senses; quotation; one deliberate figure.

Fix: the literal description.

### `heard:fits-anywhere`

*All media.*

Look for a sentence that would fit unchanged into another company's or another topic's text. Swap in a different subject's name: if the sentence still reads true, it was never about this subject.

Leave: required boilerplate (legal, safety).

Fix: the sentence only this writer could write, with a name, a number or a decision in it.

### `heard:hyphen-habit`

*All media.* House style, weak alone: hyphens kept in compounds after a linking verb, and after -ly adverbs. Follow the target style.

## flat

Every sentence and paragraph weighs the same: the same length, confidence, polish and landing. From the shape alone the reader cannot tell which point counts, so they give every point the same weight, usually too little.

**Test:** can the reader tell from the shape which sentence matters most?

### `flat:buried-fact`

*All media.*

Look for the strongest fact in the piece (the measured result, the decision, the date) sitting mid-paragraph behind context and claims, where a skimming reader misses it. A rewrite that cleans every sentence usually keeps the source's order, and the burial with it.

Leave: narrative that withholds an outcome on purpose; reference entries with a fixed field order.

Fix: move that fact to the first sentence of its paragraph, or to the opening of the piece, and cut what it makes redundant.

```text
Before: Support spent the spring reorganising its queues, a change that touched every shift. First replies arrive in 2 hours instead of 9.
After:  First replies to support tickets arrive in 2 hours instead of 9, after a spring reorganisation of the queues.
```

### `flat:length-band`

*Blog, email, social. Scanner.*

Look for five consecutive sentences within a five-word spread, all 8 to 28 words long.

Leave: procedures, legal text, short messages.

Fix: let length follow content: short where a point lands, long where reasoning runs.

### `flat:no-short`

*Blog, email. Scanner.*

Look for a text over 200 words in which every sentence is six words or longer.

Leave: docs; legal text.

Fix: let one central point stand alone in a short sentence.

### `flat:para-sameness`

*Blog, email, social. Scanner.*

Look for five or more paragraphs whose sentence counts differ by at most one.

Leave: docs; deliberately list-like formats; verse stanzas.

Fix: size paragraphs by importance. Allow one long one and one single line.

### `flat:no-hedge`

*Blog, email, social. Scanner.*

Look for a piece over 600 words in which no claim is unsure, or in which the same mild hedge is smeared over every claim.

Leave: docs, specs and legal text, which should be certain; short pieces.

Fix: hedge exactly where knowledge is soft and state plainly where it is not. Never hedge a fact to quiet the scanner.

### `flat:all-punch`

*Blog, social, creative.*

Look for every sentence tuned for impact, nothing allowed to be plain, every paragraph ending on a beat. Shares its count with `steered:maxim`.

Leave: very short copy (headlines, taglines).

Fix: leave some sentences unemphatic, doing nothing but carrying information. That plainness is the slack; a planted typo or an inserted filler word is fabrication.

### `flat:bold-scatter`

*Blog, email, social; lightly in docs.*

Look for three or more bold spans in one paragraph of prose, so nothing stands out.

Leave: reference docs bolding UI labels or defined terms; one central warning.

Fix: unbold, and let sentence order carry the emphasis.

### `flat:label-list`

*Blog, email, social; docs where labels aid lookup.*

Look for three or more consecutive bullets led by a bold term and a colon, where the text after the colon only restates the term.

Leave: reference docs comparing options; parameter lists; glossaries.

Fix: a sentence that says what changed, or a plain list without labels.

### `flat:heading-echo`

*Blog, docs.*

Look for a heading followed by a short line restating it before the content starts, such as a first sentence of five words or fewer that reuses the heading's main word.

Leave: a first sentence that adds what the heading does not say.

Fix: delete the echo.

### `flat:heading-scraps`

*Blog, email, im, docs.*

Look for headings over sections only a sentence or two long, or a short answer chopped into overview, points and conclusion: three or more sections under 40 words each.

Leave: reference pages of many short entries (API listings, FAQ).

Fix: fold the sections into paragraphs.

### `flat:punct-monotony`

*Blog, email. Very weak; read it only alongside `flat:length-band`.*

Look for a text over 500 words with no semicolon, colon, parenthesis or dash and sentences locked in a narrow band. Models that suppress dashes drift here.

Leave: plain-language docs, im, writing for children, writers who do not use them.

Fix: never add punctuation for its own sake. Recast where a relation is buried.

### `flat:line-per-para`

*Blog, email.*

Look for four or more consecutive single-sentence paragraphs of 12 words or fewer, outside media where that is the norm.

Leave: social, verse, scripts, chat.

Fix: group related sentences.

### `flat:even-weight`

*Blog, email, creative.*

Look for every point getting the same treatment (sentence count, structure, symmetric sections) whatever its importance.

Leave: comparison tables; parallel reference entries.

Fix: spend space where it counts, and give the obvious point one sentence.

### `flat:no-stance`

*Blog, social, personal email.*

Look for neutral reporting where the genre invites a view: no first person, no reaction, no doubt, no humour, so it reads like a press release.

Leave: reference, technical, legal and encyclopedic text, where neutral is the right voice. Never inject opinion there.

Fix: say what the writer thinks and why, at the strength they hold it. Ask for the writer's view; never invent one.

## elsewhere

The text is addressed to someone other than its reader: the requester (praise, compliance notes), a reviewer of a change (what was replaced), an imagined novice (an analogy for everything), a chat window (emoji, arrows, title case), or an objector left over from the drafting conversation. The reader feels they are reading someone else's mail.

**Test:** who is this addressed to, and is that the person reading it?

### `elsewhere:flattery`

*All media; email and im replies most. Scanner.*

Look for praise for the question, or agreement with the reader, before any content. The scanner's list is `Great question` and `You're absolutely right`; also read for `Love this question` and `What a thoughtful question`.

Leave: real thanks in correspondence that names what the person did.

Fix: answer. Acknowledge specifically or not at all.

### `elsewhere:change-narration`

*Docs. Scanner: `unread:compliance-note` catches the line reporting that a request was followed (`as requested, I kept`).*

Look for docs and comments describing the thing relative to an older version or to the work session (`as discussed`, `instead of the previous`, `now also handles`, `per review`, `was added to replace`), and change summaries that reassure about compliance or list what was kept or avoided.

Leave: text whose subject is the change (release notes, upgrade guides, changelogs, commit messages). Even there, skip the assurances and the lists of what stayed the same.

Fix: describe the current state. In a change note, say what changed and why.

### `elsewhere:analogy-entry`

*Blog, docs, email. Scanner (suppressed in creative).*

Look for every concept entering through an analogy, often looser than the fact and often stacked. The scanner's list includes `It's basically a` and `Think of this as`.

Leave: one analogy where the plain account is truly harder; a stated novice audience.

Fix: state the mechanism. Use at most one analogy per idea, and never one abstraction to explain another.

### `elsewhere:chat-format`

*All media, with per-medium suppression. Scanner: `elsewhere:emoji`, `elsewhere:title-case`, `elsewhere:arrows`.*

Look for chat-window styling in a document: emoji as headings or bullets; headings in title case (three or more words, mostly capitalised); unicode arrows from the scanner's list, such as `→` and `⇒`, standing in for verbs; curly quotes inside code or plain text; unicode bold letters; a level-1 heading repeating the title.

Leave: emoji that carry meaning in social and im; house styles that mandate title case; arrows in notation (navigation trails, state machines, diagrams, code); status symbols.

Fix: sentence case; a verb naming the relation in place of an arrow; plain bullets.

### `elsewhere:known-context`

*Email, im.*

Look for a reply that hands readers back their own message before answering: `As you know`, `As you mentioned`, `To answer your question`, `You're asking about`.

Leave: standalone documents for readers without context; a recap for people new to a thread.

Fix: put the decision first, and add only material that might change the reader's view.

### `elsewhere:assumed-context`

*Docs, email, blog.*

Look for undefined terms, skipped steps and references to things the reader never saw. Read as the target reader and list what they would need. `landing.md` has the full assumed-knowledge check.

Leave: in-group channels where context is shared.

Fix: define the term once, add the step, or link.

### `elsewhere:channel-mismatch`

*All media.*

Look for a form that belongs to another medium: a headed report sent as a chat message, letter framing in im, social-post rhythm in a doc, an essay wrapped round a procedure. Judge against the medium's section in `media.md`.

Fix: adopt the medium's form.

### `elsewhere:ghost-critic`

*Blog, email, docs.*

Look for answers to objections that no one in the text made: `Don't get me wrong`, `Before anyone objects`, `This is not to say`, `Some might say`, `You might think`.

Leave: an objection credited to someone and then answered; FAQ; scope notes that inform (what the guide does not cover); a misconception readers really hold.

Fix: remove the defence. If a true point hides in it, make that point directly.

### `elsewhere:straw-option`

*Docs, blog.*

Look for an alternative nobody would consider, raised and knocked down in passing, left over from an argument during drafting. Several of these on different side topics give it away. Triggers: `An obvious approach would be`, `The naive fix`, `One might be tempted`, `A tempting approach`, each credited to no one and never revisited.

Leave: design records comparing live options; tutorials flagging mistakes readers really make.

Fix: cut. If the piece needs the constraint, state it positively.

### `elsewhere:report-wrapper`

*Im, email, docs (pull request and commit text).*

Look for a small update wrapped in status-report sections, or a few-sentence answer under headings and bold labels: three or more headings or bold labels in under 150 words.

Leave: a large change where every section has something in it; mandated templates.

Fix: one or two sentences.

### `elsewhere:clerk-register`

*Email, im, docs (comments).*

Look for service-desk phrasing in a peer exchange: `apologize for any inconvenience`, `don't hesitate to`, `rest assured`, `with the utmost care`, `your patience is appreciated`.

Leave: real customer-service writing (still prefer specifics).

Fix: a plain peer register with specifics.

## Leave alone: general list

Each check carries its own leave cases. These apply to every check:

- Polish: clean grammar and a consistent style. Many writers are trained or edited.
- Mixed registers, or clinical next to emotional: technical people, young writers, neurodivergent writers, pages with many authors.
- Dry or bland prose with no specific tells.
- Formal or academic vocabulary in general. Only specific words are overused.
- Missing citations, on their own.
- Salutations and sign-offs.
- Clean, complex formatting from templates or visual editors.
- Secondhand text: quotations, titles, proper names, phrases under discussion, sample bad sentences in a guide.
- Fixed strings that must match exactly: code, CLI options, file paths, links, error text, product names, defined terms, legal wording, front matter.
- Genre conventions: abstracts, executive summaries, top-down news, uniform procedures, legal hedging, repetition in verse.
- Hedges, absolutes, negations and scope words in law, medicine, science and security writing. They are content. Never delete them for style.
- Text written before chat models were public (late 2022). Matches there are coincidence.
- People who have absorbed model phrasing. A tell shows an effect on the reader, not who wrote the text. Edit for the reader and accuse no one.
- Blanket bans. No check here forbids every adverb, every passive, every list of three, every question opener or every colon. Flag the predictable, repeated, decorative use.
- Single hits. Act on clusters.
