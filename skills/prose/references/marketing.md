# Marketing copy and social posts

Marketing copy here means landing pages, product pages, and launch or offer emails. A social post means one post or a short standalone piece. The first half of this file covers marketing copy; the second covers whether a social post is worth passing on.

Several checks are marked **Hype risk**. Pushed too hard, they inflate the copy or manufacture suspense, so each carries a bound. The bound overrides the fix.

Each check gives its id, the catalogue category in brackets, the media it covers, the test, when it does not apply, and the fix. Every check runs when drafting and when reviewing unless it says "Drafting only".

Contents:
- Before drafting
- The order the reader needs
- Marketing checks
- Social posts: worth passing on

## Before drafting

Settle these five first. If one is missing, ask the user. When no one can answer, write the copy from what is known and list the question after it. Never invent any of them, because every claim in the copy is limited by what the user supplied.

1. **One reader.** A role or situation, not a demographic sweep. A page for two readers with different wants becomes two pages.
2. **One outcome.** The single change this reader wants that the offer delivers. Other benefits support it or go.
3. **One primary action**, and optionally a cheaper fallback for readers who aren't ready.
4. **The proof the user has**: named quotes, counts, customers they can cite, a track record. Nothing else counts as proof.
5. **The real terms**: price, commitment, cancellation, guarantee, any deadline. Leave out any you don't have.

## The order the reader needs

A cold reader settles these questions in this order, and the page answers them in the same order. Keep each answer short until the reader has a reason to want more.

1. **What is this, and is it for me?** The headline names the outcome the reader gets, in the reader's own terms; the line under it names the thing sold and who it is for. A stranger should know at a glance what is on offer and for whom.
2. **What problem does it remove?** The obstacle, stated concretely, as the reader would describe it to a colleague.
3. **Why believe it?** Specific, attributed proof, next to the claim it supports.
4. **What would I have to do?** A short path to starting, then the price and terms. If the reader is moving from something they use now (a spreadsheet, another tool, existing records), say in a line what carries over and what they must redo. If the material doesn't say, leave the line out and ask the author.
5. **What do I click, and what happens next?** One primary action, repeated at natural stopping points. A lighter fallback is optional.
6. **What changes afterwards, and what stays the same if I wait?** One or two plain lines near the action. This step is optional.

In a launch email, merge the first two: the opening lines say what shipped and who it is for. A product page may add a what's-included section and a list of common questions after step 4. An about page says what the company does for customers before telling its history.

Tie each benefit to the feature or mechanism that delivers it. The failure to look for is a benefit with nothing behind it, more than a list of features.

## Marketing checks

The checks most often needed come first.

**mk-reader-is-subject** (`elsewhere`). All marketing. Count the opening sentences whose subject is the company or "we", and look for `We're excited to`, `We're proud to` and `At [Company], we`. An opening about the company's pride, excitement or journey tells the reader the page is not about them.
- Does not apply: the company's own action is the news, as in an acquisition, a policy change or an apology. Even then, the second sentence says what changes for the reader.
- Fix: open with the reader's situation or the outcome. Company history shrinks to a line or two of credential, placed with the proof.

**mk-headline-says-what** (`empty`). Landing pages, product pages, email subject lines. Hide everything but the headline and the line under it. Can a stranger say what the product does and for whom? A clever line, an abstraction or a slogan fails. So does a headline that names only the mechanism or a feature (`counts the words for you`, `invoices from the source file`): it tells the reader how the product works before they have a reason to care.
```text
Mechanism: Incremental snapshots every fifteen minutes
Outcome:   When your laptop dies, you lose fifteen minutes of work at most
```
- Does not apply: a campaign page where the product is known from context, such as a page inside the product's own site.
- Fix: put the reader's outcome in the headline: what they get, or the chore that stops. Use the plain name of the thing there only when the outcome cannot fit, as on a product page for a category the reader already shops in. The mechanism moves to the line under it, where it becomes the reason to believe. Keep wit only where the plain meaning still comes through.

**mk-swap-test** (`heard`). All marketing; start with the one-line description, the hero line and the boilerplate. Put a competitor's name in place of the product. If the sentence still holds, it fails. Stock verbs applied to a category noun (`empower`, `unlock`, `streamline`) are the usual sign.
- Does not apply: copy whose job is to explain a new category to newcomers, as long as a line that sets this offer apart follows.
- Fix: name the mechanism, constraint, audience or result that only this offer has.

**mk-one-sentence-summary** (`hiding`). All marketing. Write the sentence a customer would use to describe the offer to a friend. If it needs category nouns (`platform`, `solution`, `suite`) or runs longer than one breath, it fails.
- Does not apply: technical spec sheets for buyers who use that vocabulary themselves.
- Fix: use the customer's words and put that sentence near the top. Reuse it unchanged everywhere a one-line description appears.

**mk-proof-real** (`sold`). All marketing and social posts. Never skip. Every number, named customer, quotation, logo and award must come from the user's material; anything else is invented, and so is unattributed praise in quotation marks. Then compare each claim's reach with its proof. A promise wider than the fact behind it is an overclaim even when the fact is real.
```text
Fact:      Tested on the 40 printer models listed below.
Claim:     Works with the printer models we tested.
Overclaim: Works with any printer.
```
- In a draft the user asked to have gaps marked, a placeholder is fine: `[ADD: customer quote, name and role]`. Otherwise ask the author for the proof after the copy.
- Fix: use only supplied proof, attributed by name and role, beside the claim it supports. With no proof, cut the claim or narrow it to what can be shown. Stories follow the same rule: they are true, or labeled as illustrative.

**mk-one-primary-ask** (`flat`). Landing pages, product pages, emails. Count the distinct action labels. More than one primary action plus one fallback fails, and so does one action appearing under different labels.
- Does not apply: pricing pages with one action per tier that share a verb; navigation links.
- Fix: choose one action, keep its label identical each time, and repeat it after major sections.

**mk-ask-label-honest** (`sold`). Buttons, links, email action lines. Never skip. Compare each label with what happens after the click: a card required, a sales call, a paid tier. A label that hides that, or calls something free or no-commitment when it isn't, fails. A vague label such as `Learn more` on a purchase step fails too.
- Fix: write the label as the reader's action and its real result (`Start a 14-day trial`, `Book a call`), and state the conditions beside it.

**mk-short-path** (`hiding`). Landing pages, product pages, launch emails. Look for a how-to-start section. If there is one, count its steps. Each should be one thing the reader does, and there should be few, usually under five. Steps that describe the vendor's internal process fail, and so does a long onboarding presented as simple.
- Does not apply: one-click purchases; emails where the action is the only step.
- Fix: a few reader-action steps, the first one small and concrete. Detailed onboarding moves to its own page.

**mk-terms-near-ask** (`hiding`). Landing pages, product pages, offer emails. Are the terms the user supplied (price, commitment, cancellation, guarantee) visible within sight of the primary action? Buried terms make the reader hesitate at the moment they would act.
- Does not apply: the user supplied no terms. Never invent a guarantee or a cancellation policy.
- Fix: put the real terms in one line beside the action.

**mk-problem-reader-recognises** (`steered`). All marketing. **Hype risk.** Is there a concrete obstacle, in the reader's terms? A list of features with no problem fails. So does a melodramatic problem, a problem framed as a rhetorical question, or an opener such as `Tired of`, `Struggling with` or `Let's face it`.
- Does not apply: launch emails to existing users, who already know the problem. There the news comes first.
- Fix: state the obstacle flatly and concretely. Name a feeling only when it is specific and the reader would own it, never as a stock emotion.
- Bound: invent no enemy, villain or injustice. Open with no question the reader is meant to answer yes to.

**mk-after-picture-concrete** (`sold`). Landing pages, product pages. **Hype risk.** The description of success is vague uplift: transformation, peace of mind, becoming someone. Look for `Imagine a world`, `Imagine if` and `transform your`, and for identity or status promises with no observable change behind them.
- Does not apply: there is nothing to describe beyond the outcome already in the headline. Then leave the section out.
- Fix: state one observable difference (a task gone, time freed, a number changed), drawn from supplied proof where possible.
- Bound: no status or identity promises, and no second-person daydream.

**mk-cost-of-waiting** (`steered`). Landing pages, offer emails. **Hype risk.** Optional, and usually left out. Look for a line on what stays the same without the product, and for alarm phrasing such as `Don't let`, `before it's too late` and `What happens if nothing changes`.
- Does not apply: most copy. Leave the line out whenever it would only add pressure.
- Fix: at most one plain sentence stating the ongoing cost as fact.
- Bound: no threats, no catastrophising, no rhetorical questions about the reader's future.

**mk-urgency-real** (`sold`). Offer emails, landing pages. **Hype risk.** Never skip. Check every deadline, scarcity claim and countdown against the user's material, including `Limited time`, `Only a few left`, `Act now` and `Don't miss out`.
- Fix: state a real deadline as a date, with what changes after it. With no real deadline, write no urgency line.

**mk-fallback-ask**. Landing pages, product pages. Drafting only. Does a reader who isn't ready have a lower-commitment next step, such as a demo, a sample, a guide or the pricing page?
- Does not apply: short emails, social posts, pages whose primary action is already cheap, or a user with nothing to offer.
- Fix: one secondary action, visually lighter than the primary one, with an honest label (mk-ask-label-honest).

**mk-email-shape** (`steered`). Launch and offer emails. The first two lines state the news or the offer, so the preview shows the point. The email makes sense when forwarded alone. It has one action. The subject line states what is inside.
- Does not apply: personal one-to-one email.
- Fix: put the news first, make the email self-contained, give it one action, and write a subject that says what it contains.
- Bound: no curiosity-gap subject lines (`nobody talks about`, `The secret to`) and no fake reply or forward prefixes.

Don't add these on your own initiative, because they work by distorting the reader's judgment, not by informing it: anchor or strikethrough pricing, loss-framed or stacked deals, expiring credits, insider or invite-only framing, and reframing a topic to provoke anger.

## Social posts: worth passing on

Run these on one draft post or short piece. Nearly all of them reduce to one question: does the person who passes this on gain something, without becoming someone's advertiser? They gain when it helps someone they know, or shows they are informed.

**sh-payload-in-post** (`steered`). Social posts, threads, newsletters. The first lines hold the finding, tip or claim itself, not a promise of it. A hook, a thread, a link or an engagement gate that withholds the useful thing fails; look for `A thread`, a thread emoji, `Here's what happened`, `Comment [word] and I'll send` and `You won't believe`. An opener that only announces (`Ferrule 3.0 is out.`) gives a reader who doesn't use the thing no reason to stop.
- Does not apply: link posts whose job is to point at a long piece. Even then, state the main finding in the post.
- Fix: lead with the best point, so the post still delivers if the reader stops after two lines. For a release, the best point is what the release lets someone do, or what it fixes for them.

**sh-forward-to-whom** (`elsewhere`). Social posts, newsletters. Name the specific kind of person you would send this to. "Anyone interested in X" fails. Then check that the post gives that person something: a fix for a problem they have, a fact they want before a decision, a thing to try. A post that ends on thanks and a link gives the sharer nothing to pass on.
- Does not apply: announcements read only by an existing audience, such as a project's own channel, and personal updates. A public release post reaches non-users, so the check applies to it.
- Fix: narrow the audience and the situation. A narrow post travels further, because it brings a specific recipient to mind.

**sh-retell-one-sentence** (`empty`). Social posts, short promotional pieces. Write the one-sentence retelling a reader would give a friend. If the subject drops out, so that people would retell the joke or the anecdote without the product, idea or source it was meant to carry, the post is entertainment with nothing attached. If the retelling needs the whole post, the post is too complex.
- Does not apply: personal or community posts with nothing to carry.
- Fix: make the subject the cause of the interesting thing, not its backdrop. Then cut the setup until the post fits one sentence.
- Bound: the reverse failure is the subject jammed in so often that the post reads as an ad. Mention it once, where it does the work.

**sh-one-new-thing** (`empty`). Social posts. **Hype risk.** Is there at least one specific, checkable detail the target reader probably didn't know: a number, a result, a mechanism, a finding that runs against expectation?
- Does not apply: thanks, congratulations, event logistics.
- Fix: surface the concrete detail. It must be true and its source known. Keep any promise in the post as narrow as the project's real guarantee (mk-proof-real).
- Bound: don't dress an ordinary fact up as a revelation (`Most people don't know`, `nobody talks about`, `changes everything`). Make no contrarian claim the post doesn't support.

**sh-self-contained** (`elsewhere`). Social posts, threads, forwarded email. Read the post as a stranger who saw only this item. Earlier posts, `as I said`, an unexplained abbreviation and the rest of the thread are context that reader lacks.
- Does not apply: replies inside a conversation.
- Fix: add the missing clause of context, or cut the reference.

**sh-plain-words** (`hiding`). Social posts, and descriptions of a product in any copy. Would a user say this sentence aloud to a friend? Category nouns and stacked modifiers fail.
- Does not apply: posts for specialists who use that vocabulary themselves.
- Fix: use the phrasing a satisfied user would use. This shares a root with mk-one-sentence-summary.

**sh-feeling-from-fact** (`steered`). Social posts. **Hype risk, the highest in this file.** A flat post reports a vague or incremental change with no consequence, so nobody has a reason to react. Is there a concrete size, a consequence, or a thing the reader can do?
- Does not apply: routine information such as schedules or changelogs, where flat is correct.
- Fix: state the real size or consequence of the fact in concrete terms, or what the reader can do about it.
- Bound: raise the feeling by no other means. No intensifiers, no outrage framing, no anxiety hooks, no invented time pressure, no reframing meant to make the reader angry. If the plain fact carries no feeling, the post stays plain.

**sh-humor-from-subject** (`heard`). Social posts. Could the joke move onto any brand or topic unchanged? Who is its target?
- Does not apply: posts with no humor.
- Fix: draw the joke from a real property of the subject, and aim it at the powerful or at frustrations everyone shares, never at a vulnerable group. When unsure, cut the joke.

**sh-share-prompt-bait** (`steered`). Social posts. Is the closer a generic engagement grab, such as `Agree?`, `Thoughts?`, `Like if you`, `Share if you`, `Tag someone who`, or a question tacked on only to draw comments?
- Does not apply: a real question the poster wants answered, or a prompt that names a narrow recipient and fits the content.
- Fix: end on the content. Ask a question only when the answers will be used.

**sh-recurring-moment**. Practical tips. Drafting only, optional. Is the tip tied to a concrete situation the reader will meet again? A tip with no such moment is forgotten before it would help.
- Does not apply: news, opinion, and tips with no recurring trigger.
- Fix: anchor the tip to that moment in one clause. Don't invent a situation.
