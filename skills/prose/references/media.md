# Media

A medium changes what the reader expects, so it changes which catalogue checks apply and adds checks of its own. Each item carries its catalogue category in brackets. Each section ends with the scanner rules that `--channel <medium>` turns off. DEBRIS is never turned off.

## Contents

- [blog](#blog)
- [social](#social)
- [email](#email)
- [im](#im)
- [docs](#docs)
- [creative](#creative)

## blog

The default medium: prose read start to finish by a reader who chose to open it and can leave at any line. Every catalogue check applies. The checks that weigh most sit at the edges of the piece and in its shape:

- Openings [heard, empty, sold, steered]: `heard:any-opener`, `empty:windup`, `sold:imagine`, `steered:drumroll`.
- Endings [steered, empty, heard]: `steered:lesson-tag`, `empty:recap`, `empty:hopeful-close`, `heard:outlook-section`.
- Shape [heard, empty, flat]: `heard:mold`, `empty:nested-recap`, `flat:buried-fact`, `flat:para-sameness`.

Scanner: `--channel blog` suppresses nothing.

## social

Short lines and fragments are normal here, emoji can carry meaning, and posts compete for a reader who is scrolling. The tells are templates built to win the first glance with nothing behind it. Whether a reader would pass the post on is checked in `marketing.md`.

- `social:keep-test` [empty]: find the one thing a reader would save: a tool, a step, a number with its context, a named decision. If there is none, the post gives nothing to keep. Ask the writer for it; never pad.
- `social:argue-test` [flat]: find a claim someone could dispute, a tradeoff left open, or a story that refuses a moral. If there is none, the reader has nothing to answer.
- `social:hook-template` [heard]: a template opening: hook, three points, mic-drop; belief-then-counter; an everything-changed opener; a withheld subject built to force a click; three rhetorical questions in a row; a burst of short statistics; an opinion staged as a dialogue between two roles; a proverb. Fix: begin with the concrete event.
- `social:line-stack` [flat]: one sentence per line from the top of the post to the bottom. Fix: paragraphs of two to four sentences. One deliberate single line is fine.
- `social:beg-reply` [steered]: begging for interaction: `Agree?`, `Drop a comment`, `Tag someone who`, `Thoughts?`, `Who's with me?`. Fix: one specific question the post earned, or stop.
- `social:announce-glow` [sold]: announcement emotion words: `beyond grateful`, `dream come true`, `excited to share`, `pinch me`, `thrilled to announce`. Fix: state what happened.
- `social:milestone-post` [heard]: emotion word plus announcement, team thanks, generic lesson, emoji close. Flag only when the whole sequence is present and every beat is generic. Fix: one specific detail per beat, or fewer beats.
- `social:pre-claim-disclaimer` [steered]: `Hot take:`, `I don't usually post`, `Unpopular opinion:`. Fix: skip it and make the claim.
- `social:hook-confession` [steered]: a setback story told as bait that swerves into a neat moral. Fix: keep the mess, the dates and the numbers, and leave out the lesson.
- `social:caps-and-dots` [steered]: an all-caps word of four or more letters that is not an acronym; words split by periods for spoken stress (three or more one-word sentences in a row). Fix: earn emphasis with a specific.
- `social:arrow-flow` [elsewhere]: `X → Y → Z` as a sentence. Fix: a sentence with verbs.
- `social:tag-farm` [sold]: five or more mentions or hashtags in a closing block. Fix: tag only the people who figure in the post; use a few hashtags inside the text, or none.
- `social:emoji-markers` [elsewhere]: emoji as bullets and section breaks. Fix: keep only the emoji that mean something.
- `social:reach-talk` [elsewhere]: explaining reach mechanics to readers. Fix: ask plainly, or do not ask.
- `social:bio-tail` [elsewhere]: a formal credential paragraph at the bottom. Fix: fold the credential in where it gives context, or cut it.
- `social:false-thread` [unread]: thread markers on a single post: `🧵`, or `1/` closing the opening line. Fix: remove them.
- `social:canned-reply` [heard]: generic comment replies: `Great insights`, `Love this`, `So true`, `Well said`. Fix: engage one particular point of the post, or say nothing.
- Links: platforms treat outside links differently and change their treatment. Check the platform's current norms; apply no fixed rule.
- Keep: fragments, short lines, emoji that carry meaning.

Scanner: `--channel social` suppresses `elsewhere:emoji`, because emoji belong to the medium.

## email

One recipient, one purpose, a reply expected. The tells are template greetings and closings, office filler, and asks that are vague, multiple or buried. Run the clarity checks in place of the originality checks: an unoriginal email that is clear has done its job.

Clarity checks, run first:

- The reader knows the purpose by the second sentence.
- There is one request.
- A reply takes about a minute.
- Nothing is vague enough to need a follow-up exchange.
- Agreeing takes no effort, because a time or an option is offered.
- The register suits the relationship, and the length suits the job.

Checks:

- `email:ask-shape` [hiding]: more than one ask; the ask at the bottom; a vague call to action instead of a time or an option; a postscript carrying the real request. Fix: one ask, near the top, answerable.
- `email:length` [empty]: longer than its job, or opening with background the reader already has. Fix: cut to the purpose.
- `email:greeting` [heard]: `Hope you're having a great week`, `I hope this email finds you well`, `Trust all is well`; a weekend pleasantry to a stranger. Scanner: `heard:email-greeting`. Fix: open on the point.
- `email:closing` [heard]: `Looking forward to your reply`, `Please don't hesitate to reach out`, `Thanks in advance`; several sign-offs stacked. Fix: one sign-off.
- `email:office-filler` [empty]: `As per my last email`, `At your earliest convenience`, `I wanted to reach out`, `Kindly note`, `This is to let you know`. Fix: cut it, or say it plainly.
- `email:office-jargon` [heard]: `bandwidth`, `circle back`, `on my radar`, `sync up`, `take this offline`. Fix: the plain verb.
- `email:empty-compliment` [sold]: a compliment with nothing specific in it. Fix: name the specific thing, or delete it.
- `email:courtesy-stack` [flat]: several politeness phrases in one message. Fix: one thanks.
- `email:request-hedge` [hiding]: `I was wondering if perhaps`, `if it's not too much trouble`, `would you mind possibly`. Fix: ask once, directly and politely.
- `email:subject` [heard]: subjects such as `Checking in`, `Quick question`, `Touching base`. Fix: a subject naming the topic and the ask.
- `email:formality-fit` [elsewhere]: a register wrong for the relationship, stiff to a regular contact or chummy to a stranger. Fix: match the relationship.
- `email:filled-template` [unread]: reads like a form with the slots filled in. Fix: write to this person.
- Keep: salutations, sign-offs, and "let me know" with a concrete ask and a date.

Scanner: `--channel email` suppresses nothing. Messages are usually too short for the shape notes to fire.

## im

Fast, short, shared context, casual register. Shape metrics mean nothing on three sentences. The tells are memo register, filler, apology prefaces, and messages too long or too structured for chat.

- `im:ask-last` [hiding]: the action item buried mid-message or at the end. Fix: lead with it.
- `im:too-long` [elsewhere]: more than about five sentences, or a block with no breaks. Fix: move it to a thread, doc or email, and post a one-line summary first.
- `im:memo-register` [elsewhere]: `Please be advised`, `With regard to your message`, `At your earliest convenience`. Fix: write it as you would say it.
- `im:visibility-filler` [empty]: `for visibility`, `Just wanted to flag`, `Raising this here`. Fix: say what you need from whom.
- `im:sorry-prefix` [hiding]: `I might be wrong, but`, `Quick dumb question`, `Sorry to bother you, but`. Fix: drop the prefix and ask.
- `im:emoji-pile` [sold]: three or more emoji in a brief message, pumping up warmth or cushioning an ask. Fix: one, or none.
- `im:letter-frame` [elsewhere]: greeting, body, sign-off. Fix: just the message.
- `im:report-format` [elsewhere]: headings and bold sections in a chat reply. Fix: plain sentences.
- `im:shared-context` [empty]: re-explains what the channel already knows. Fix: cut.
- `im:link-drop` [empty]: a link with one line of context and nothing on what it says. Fix: one sentence on what the link says and why to open it.
- Keep: lowercase, abbreviations, fragments, emoji reactions, "let me know".

Scanner: `--channel im` suppresses `flat:length-band`, `flat:no-short`, `flat:para-sameness`, `flat:no-hedge`, `steered:punch-close`, `elsewhere:title-case`, `elsewhere:emoji`, `heard:opener-run`, `heard:ordinal-paras`, `unread:duplicate-block`. A few sentences are too few for shape metrics, emoji and casual repetition are native, and people re-paste messages.

## docs

Read mid-task, often out of order, by someone who must act. Uniform shape, even rhythm, certainty and repetition are correct here. The tells are words that play down difficulty, vague specs, drifting terms, and text addressed to a reviewer or a work session instead of the user. Reference docs, CLI help, release notes and migration guides have further checks in `doc-types.md`.

- `docs:step-no-result` [unread]: a step gives the action but not what the reader should see afterwards. Fix: add the observable outcome.
- `docs:late-prereq` [unread]: a permission or tool first mentioned mid-procedure. Fix: a before-you-start list.
- `docs:easy-talk` [steered]: in instructions, `all you need to do`, `easily`, `obviously`, `simply`, `straightforward`. A stuck reader hears these as blame. Fix: the exact action and its observable result.
- `docs:soft-spec` [hiding]: `as needed`, `in most cases`, `normally`, `should`, `usually` in a procedure with no exception named. Fix: state the condition and what to do when it fails. Leave: requirement keywords with defined meanings in a standard.
- `docs:term-drift` [hiding]: see `hiding:name-rotation`.
- `docs:dont-only` [hiding]: a prohibition with no permitted alternative. Fix: the correct action first, the forbidden one second.
- `docs:flat-warnings` [flat]: every note and warning at one weight. Fix: rank them by consequence; data loss gets the strongest block.
- `docs:essay-wrap` [elsewhere]: a narrative intro and outro around a procedure. Fix: cut them, or move them to a separate concept page.
- `docs:self-description` [empty]: sentences describing the page itself in place of saying what it says: `compiled from`, `the table below`, `this page covers`. Fix: state the content. Leave: provenance, methods and conventions readers cannot infer.
- `docs:pr-handoff` [elsewhere]: status-report sections on a small change; session residue (`per review`, `Phase 2:`). Fix: one or two sentences describing the change.
- `docs:change-narration` [elsewhere]: see `elsewhere:change-narration`.
- `docs:virtue-tail` [empty]: see `empty:virtue-tail`.
- `docs:noun-pile` [hiding]: see `hiding:noun-pile`.
- Keep: uniform shape, even rhythm, certainty, repeated warnings, menu paths with `>`, arrows in notation, bold UI labels, labelled parameter lists.

Scanner: `--channel docs` suppresses `flat:length-band`, `flat:no-short`, `flat:para-sameness`, `flat:no-hedge`, `steered:punch-close`, `heard:opener-run`, `heard:ordinal-paras`, `unread:duplicate-block`, `elsewhere:arrows`. Procedures should be uniform and certain, steps enumerate and repeat their openings, warnings repeat on purpose, and menu paths and state changes use arrows.

## creative

Fragments, repetition, ambiguity and characters who speak in clichés are craft here. Judge by the effect on the reader. The vocabulary, brochure and recap checks still apply; fiction is no excuse for them.

- `creative:spelled-meaning` [steered]: the closing sentence interprets the story, turning the concrete moment before it into a general truth. Starters: `And that was when`, `In the end,`, `It was then she understood`, `Sometimes the`. Fix: end on the action or the image.
- `creative:shared-voice` [flat]: every character shares vocabulary, sentence length and wit, and all dialogue is grammatical. Fix: give characters different stakes, tics, interruptions, wrong answers, sentences that trail off.
- `creative:tidy-scenes` [flat]: every scene closes its loop on a beat. Fix: leave threads open, and end some scenes mid-motion.
- `creative:no-rest` [flat]: nothing idles; every line works for plot or character. Fix: allow dead time.
- `creative:mirror-cast` [flat]: paired characters whose objections and turns arrive in matching sizes. Fix: make it lopsided, so one person has more at stake.
- `creative:even-senses` [flat]: each sense gets its turn per scene, as if rationed. Fix: let attention narrow under pressure.
- `creative:default-opening` [heard]: weather, waking, a mirror or a date stamp doing an image's job: `caught her reflection`, `Sunlight streamed through`, `The rain hammered`. Fix: open on a particular image or act.
- `creative:stock-gesture` [heard]: default beats of breath, voice, chill and light, flagged in clusters only: `a flicker of`, `couldn't shake the feeling`, `knuckles white`, `the air was thick with`, `voice barely above a whisper`. Fix: the one gesture particular to this character at this moment.
- `creative:stock-names` [heard]: model-default character names (`Elara`, `Elias`, `Lyra`, `Thorne`). Flag when several appear. Leave: real people; a writer's deliberate choice.
- `creative:mood-dressing` [heard]: generic fantasy and gothic dressing in clusters (`ancient`, `echoes`, `ethereal`, `shimmering`, `whispers`). Fix: concrete objects true to the period.
- `creative:stock-sensation` [steered]: see `steered:stock-sensation`; common in fiction.
- Keep: dashes in dialogue and verse; fragments; deliberate repetition and anaphora; intentional ambiguity; characters who talk in stock phrases or with tics; analogy in a character's mouth.

Scanner: `--channel creative` suppresses `heard:em-dash`, `flat:length-band`, `flat:no-short`, `flat:no-hedge`, `steered:punch-close`, `elsewhere:title-case`, `steered:candid-pose`, `heard:stock-hook`, `empty:announce`, `steered:drumroll`, `steered:unveil`, `heard:contrast`, `heard:negation-run`, `hiding:noun-pile`, `heard:opener-run`, `steered:self-answer`, `elsewhere:analogy-entry`, `sold:imagine`, `hiding:coined-term`. Dashes mark interrupted speech, characters may say any of these phrases, and verse repeats on purpose.
