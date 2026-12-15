#!/usr/bin/env python3
"""Deterministic AI-pattern scanner for prose.

Scans text for mechanical AI-writing tells: chat debris, typography
conventions, formula phrases, and structural regularity metrics. Output is
stable and sorted, so repeated runs on the same input produce identical
results — usable as a gate in a rewrite loop.

A hit is a place to look, not an automatic rewrite. Every phrase and
typography hit must be checked against the leave-alone cases in
references/catalogue.md before editing. Only DEBRIS hits are unconditional.
Fenced code blocks (``` and ~~~) are never scanned.

Each hit prints as [SEVERITY/category:rule], e.g. [FLAG/sold:promo]. The
category is one of the eight reader-experience categories in the catalogue.

Usage:
    slop-scan.py FILE [FILE...]          scan files
    cat draft.md | slop-scan.py          scan stdin
    slop-scan.py --channel im FILE       skip checks that don't apply to IM
    slop-scan.py --allow em-dash FILE    suppress a rule, bare or prefixed
                                         (--allow heard:em-dash); repeatable
    slop-scan.py --profile .prose/voice.md FILE
                                         suppress every rule the voice profile
                                         lists under '## Scanner allowances'

Each channel suppresses the rules that its medium legitimately breaks — see
CHANNEL_SUPPRESS. Procedures are meant to be uniform; dialogue is meant to
use dashes. DEBRIS is never suppressed, by channel, --allow or --profile.

--profile reads a voice profile (Markdown). Under its '## Scanner
allowances' heading, up to the next heading, each line has the form
'- <rule-id>: <evidence>'; the rule ids are added to the allowed set exactly
as --allow adds them. Every other part of the profile is ignored here. An
unreadable profile, a malformed entry, or an unknown rule id is a usage error.

Exit codes: 0 clean (structure notes only), 1 phrase/typography hits,
2 debris present or usage error (message on stderr).
"""

import argparse
import re
import sys
import unicodedata

# --- Rule tables ------------------------------------------------------------
# (rule-id, regex, hint). Ids are bare here; CATEGORY below gives each its
# reader-experience category, and output prints "category:rule". A rule id
# may appear on several rows: each row is one regex of that rule.

# Sentence start: beginning of a line, or just after end punctuation.
_SENT = r"(?:^|(?<=[.!?]\s))"
# Prefix for a pattern that counts only when its match closes a paragraph
# (nothing after it on the line, and a blank line or the end of the text
# next). A regex comment, so the tables stay (rule-id, regex, hint).
PARA_END = "(?#para-end)"
# Stock scene-setting adjectives, for the "in today's ..." windup.
_STOCK_ADJ = (r"(?:fast-paced|ever-changing|ever-evolving|rapidly (?:changing|evolving)|digital|modern"
              r"|competitive|interconnected|hyper-connected|data-driven|dynamic|evolving|increasingly \w+)")
_APOS = "['’]"

# Leftovers from the session that produced the text. Wrong on sight, so these
# are never suppressed. Keep them unambiguous: nothing here may have an honest
# use in ordinary prose, because the writer has no way to silence a hit.
DEBRIS = [
    ("chat-opener", _SENT + r"(?:Certainly|Of course)!",
     "delete the assistant's acknowledgement; start at the content"),
    ("chat-opener", rf"^\s*Here(?:{_APOS}s| is) (?:a revised|the updated|your revised|your updated)"
     r" (?:version|draft)\b",
     "delete the assistant's acknowledgement; start at the content"),
    ("chat-closer", r"(?i)\bI hope this helps\b",
     "delete the assistant's sign-off; stop at the last useful line"),
    # Only offers to rework the text: a plain "would you like me to" is an
    # honest question in email and im, and DEBRIS cannot be silenced.
    ("chat-closer", rf"(?i)\b(?:Would you like me to|Let me know if you(?:{_APOS}d| would) like me to)"
     r" (?:expand|shorten|rewrite|revise|adjust|tweak|reformat|elaborate)\b",
     "delete the assistant's sign-off; stop at the last useful line"),
    ("cutoff", r"(?i)\bas of my last (?:training|knowledge)(?: update| cutoff)?\b",
     "delete the remark about being a model; give a real as-of date if it matters"),
    # Only the first-person form: an article about models says "as a large
    # language model, it ..." honestly.
    ("cutoff", r"(?i)\bas an? (?:AI|large) language model, I\b",
     "delete the remark about being a model; give a real as-of date if it matters"),
    ("cutoff", rf"(?i)\b(?:my knowledge cutoff|(?:in|from|based on) my training data"
     rf"|I don{_APOS}t have access to real-time)\b",
     "delete the remark about being a model; give a real as-of date if it matters"),
    ("search-residue",
     r"(?i)\b(?:in the provided (?:search results|sources)|based on the documents provided)\b",
     "delete the remark about the search; state the fact or say the record is silent"),
    ("citation-debris",
     r"utm_source=(?:chatgpt\.com|openai)|referrer=grok\.com|oaicite|oai_citation"
     r"|turn\d+search\d+|attributableIndex|\[cite:"
     r"|utm_source=(?:copilot\.com|claude\.ai)|contentReference\[|\[attached_file:|grok_card",
     "strip the tool markup, then check the claim it was attached to"),
    ("placeholder", r"\[ADD:[^\]\n]*\]",
     "fill the gap with a checked fact or cut the sentence; never invent the value"),
    ("placeholder", r"\[(?:Your (?:Name|Company)|Insert\b[^\]\n]*|Describe\b[^\]\n]*)\]?",
     "fill the blank with the real value or cut the sentence"),
    ("placeholder", r"(?i)\[add your\b[^\]\n]*\]?",
     "fill the blank with the real value or cut the sentence"),
    ("placeholder", r"\bINSERT_\w*URL\b|\bPASTE_\w+_HERE\b",
     "fill the blank with the real value or cut the sentence"),
    ("placeholder", r"(?i)\b20\d\d-XX-XX\b|\(Add your [^)\n]* here\)",
     "fill the blank with the real value or cut the sentence"),
]

# Marks of the tool, not the writer. mixed-quotes has no regex: it is a
# whole-text count, handled in scan().
TYPOGRAPHY = [
    ("em-dash", r"—|(?<!\d)–|–(?!\d)| -- ",
     "use a comma, colon, period or parentheses, unless the voice or medium uses dashes"),
    ("mixed-quotes", None,
     "pick one quote style; the text was pasted between tools"),
    ("arrows", r"[→⇒←↔⟶⟹]",
     "write the relation as a verb instead of an arrow"),
]

# Formula phrases. Each row is one shape; a rule split across several rows
# shares one hint. All case-insensitive unless the pattern says otherwise.
PHRASES = [
    # A FLAG, not DEBRIS: support staff close real email this way, and DEBRIS
    # can never be suppressed. PARA_END: only when it closes its paragraph.
    ("help-offer", PARA_END + r"(?i)\bIs there anything else I can (?:help|do|assist)\b[^.!?\n]*\?\s*$",
     "an assistant's sign-off unless a person really offers more help; usually delete it"),
    # sold
    ("milestone", r"(?i)\b(?:stands|serves) as an? (?:testament|reminder)\b",
     "cut the claim about what it means; keep the fact"),
    ("milestone", r"(?i)\bplay(?:s|ed|ing)? an? (?:vital|pivotal|crucial|key) role\b",
     "cut the claim about what it means; keep the fact"),
    ("milestone", r"(?i)\bunderscores the (?:importance|significance)\b|\bhighlights the significance\b",
     "cut the claim about what it means; keep the fact"),
    ("milestone", r"(?i)\b(?:reflects|part of) a broader (?:trend|movement|shift)\b"
     r"|\bdeeply rooted in (?:the |its |their |a )?(?:history|tradition|traditions|culture|heritage)\b",
     "cut the claim about what it means; keep the fact"),
    ("milestone", r"(?i)\b(?:a pivotal moment|key turning point|indelible mark|enduring legacy"
     r"|cannot be overstated)\b",
     "cut the claim about what it means; keep the fact"),
    ("scale-up", r"(?i)\bdefines? the next (?:era|decade)\b",
     "state the real scope: who, how often, how much"),
    ("scale-up", r"(?i)\bfundamentally (?:reshap|transform|chang|alter|redefin)\w*",
     "state the real scope: who, how often, how much"),
    ("scale-up", r"(?i)\bchanges everything\b|\breshapes? how we think about\b",
     "state the real scope: who, how often, how much"),
    ("promo", r"(?i)\b(?:nestled in|in the heart of|must-visit|boasts? an?|world-class|state-of-the-art"
     r"|cutting-edge|renowned for|rich cultural heritage|hidden gem|commitment to excellence)\b",
     "swap the brochure word for what the reader would see, use or pay"),
    ("promo", r"(?i)\b(?:breathtaking|seamlessly|effortlessly|groundbreaking)\b",
     "swap the brochure word for what the reader would see, use or pay"),
    ("hype", r"(?i)\b(?:transformative|supercharg\w*)\b",
     "name what changed, for whom, and by how much"),
    ("hype", r"(?i)\b(?:game-chang\w*|revolutioni[sz]\w*|paradigm shift|unlock the full potential"
     r"|to the next level)\b",
     "name what changed, for whom, and by how much"),
    ("credit-parade", r"(?i)\bmaintains an? (?:active|strong) (?:social media|digital|online) presence\b",
     "cut the presence claim; keep one source and what it actually said"),
    ("imagine", r"(?i)\b(?:Imagine a (?:world|future)|Imagine if every|Picture this|What if I told you)\b",
     "report what exists today instead of a scene where the thesis already won"),

    # steered
    ("self-answer", r"\bWhy\? Because\b",
     "make the statement; fold the answer into it"),
    ("self-answer", _SENT + r"(?:The|My|Your|Our|This|That)(?: [\w'’-]+){1,3}\?(?= [A-Z])",
     "make the statement; fold the answer into it"),
    ("candid-pose", rf"(?i)\bhere{_APOS}s the thing\b:?|\blet{_APOS}s be (?:honest|real)\b|\bsecret sauce\b",
     "drop the staged candour and say the point"),
    ("drumroll", rf"(?i)\bhere{_APOS}s the (?:kicker|deal|twist|catch)\b|\bhere{_APOS}s where it gets \w+"
     rf"|\bwhat (?:nobody|no one) tells you\b|\bwhat most people (?:miss|get wrong|don{_APOS}t know)\b",
     "cut the teaser and open on the fact"),
    ("drumroll", r"(?i)\bthe part (?:most people|nobody)\b|\bthis is where it gets (?:interesting|tricky|good)\b",
     "cut the teaser and open on the fact"),
    ("drumroll", _SENT + r"(?:Spoiler|Plot twist):",
     "cut the teaser and open on the fact"),
    ("unveil", r"(?i)\bthe real story is\b|\bnone of them is the real\b",
     "drop the sweep-aside; give the point with its evidence"),
    ("said-obvious", r"(?i)\bthe (?:truth|reality|answer|math) is simpler?\b|\bthe (?:hard|uncomfortable) truth\b",
     "show the evidence instead of calling it obvious"),
    ("said-obvious", r"(?i)\bthe (?:data|numbers|metrics|evidence) (?:are|is) clear\b|\bhistory is clear\b",
     "show the evidence instead of calling it obvious"),
    ("stage-direction", rf"(?i)\blet that sink in\b|\bmake no mistake\b|\bthat{_APOS}s not a typo\b"
     rf"|\bI{_APOS}ll say (?:it|that) again\b|\bread that again[.!]",
     "delete the instruction; a line that needs a second read needs rewriting"),
    ("combat-verb", r"(?i)\b(?:quietly kills|demolishes|eviscerates|obliterates|buries)\b",
     "say contradicts, weakens or does not support"),

    # empty
    ("noting", rf"(?i)\b(?:it{_APOS}s|it is) (?:important|crucial|essential) to (?:note|remember|mention)\b",
     "delete the frame and make the statement"),
    ("noting", rf"(?i)\b(?:it{_APOS}s|it is) worth (?:noting|mentioning)\b|\bit should be noted that\b",
     "delete the frame and make the statement"),
    ("connective", _SENT + r"(?:Additionally|Moreover|Furthermore),",
     "delete the link word; if the logic needs one, name it (because, so, but)"),
    # The scene noun, optionally behind stock adjectives; "in today's
    # meeting" or "in today's paper" is literal and stays silent. Market and
    # economy need an adjective: "in today's market, rates fell" is a report.
    ("windup", rf"(?i)\bin today{_APOS}s (?:{_STOCK_ADJ}[ ,]+){{0,3}}"
     r"(?:world|age|era|society|landscape|climate|environment|culture)\b"
     rf"|\bin today{_APOS}s (?:{_STOCK_ADJ}[ ,]+){{1,3}}(?:economy|market)\b",
     "start at the first sentence with content"),
    ("windup", _SENT + r"(?:In a world where|Gone are the days)\b",
     "start at the first sentence with content"),
    ("windup", r"(?i)\b(?:when it comes to|at the end of the day|in the realm of)\b",
     "start at the first sentence with content"),
    ("announce", rf"(?i)\blet{_APOS}s dive in(?:to)?\b|\bwithout further ado\b|\bhere{_APOS}s what you need to know\b",
     "make the move instead of announcing it"),
    ("recap", r"(?i)\b(?:in summary|in conclusion|to sum up|all in all|to recap)\b|^\s*Overall,",
     "end on the last new point or the next step, not a recap"),
    ("hopeful-close", r"(?i)\bthe future(?: of [\w-]+)? (?:looks bright|is here)\b|\bexciting times (?:lie )?ahead\b",
     "give the actual next event or plan, or end without one"),
    ("span", rf"(?i)\bwhether you{_APOS}re an? [\w-]+(?: [\w-]+)? or an? \w+",
     "list the real items or say who it is for"),
    ("ing-tail", r"(?<=, )(?:highlighting|underscoring|showcasing|symboli[sz]ing|emphasi[sz]ing)\b",
     "end the sentence at the fact; give an interpretation its own sentence and source"),
    ("span", r"(?i)\bfrom (?:startups to enterprises|concept to launch|beginners to (?:experts|pros|advanced))\b",
     "list the real items or say who it is for"),
    ("wordy", r"(?i)\b(?:in order to|due to the fact that|at this point in time)\b",
     "use the shorter form if it reads better (style, not a machine tell)"),
    ("wordy", r"(?i)\b(?:has|have|had) the ability to\b",
     "use the shorter form if it reads better (style, not a machine tell)"),

    # hiding
    ("unnamed-source", r"(?i)\b(?:experts (?:argue|believe|say)|some critics argue|observers have noted"
     r"|industry reports suggest|many believe|widely regarded as|described in scholarship)\b",
     "name the source and what it said, or drop the claim"),
    ("actorless", r"(?i)\bspeaks? for (?:itself|themselves)\b|\bpaints? an? (?:clear )?picture\b",
     "name who acted or who drew the conclusion"),
    # Reading instructions about a source or claim. "The value should be
    # treated as a string rather than ..." is ordinary docs, so the subject
    # has to be evidence.
    ("reading-orders", r"(?i)\b(?:figures?|claims?|accounts?|reports?|sources?|findings?|evidence|results?"
     r"|numbers?|estimates?|stud(?:y|ies)|data|statements?|coverage) should be (?:treated|read|understood|taken)"
     r" as [^.!?\n]{1,60}?\brather than\b|\bdoes not,? by itself,? establish\b",
     "report what the source says; drop the instructions on how to read it"),
    ("unnamed-source", r"(?i)\bresearch shows that\b|\bstudies show\b",
     "name the study and what it found, or drop the claim"),
    ("verb-as-noun", r"(?i)\b(?:(?:perform|conduct|undertake|execute)(?:s|ed|ing)?|carr(?:y|ies|ied|ying) out)"
     r" (?:an?|the) \w+(?:tion|ment|sis)\b",
     "use the verb hiding in the noun"),
    ("verb-as-noun", r"(?i)\b(?:make|makes|made|making) an? (?:determination|assessment|evaluation)\b",
     "use the verb hiding in the noun"),
    ("verb-as-noun", r"(?i)\bprovides? an? (?:explanation|overview|description) of\b",
     "use the verb hiding in the noun"),
    ("verb-as-noun", r"(?i)\b(?:take|takes|took|taking) into consideration\b|\bgives? consideration to\b"
     r"|\bis an indication of\b|\breach(?:es|ed|ing)? a conclusion\b",
     "use the verb hiding in the noun"),

    # heard
    ("contrast", r"(?i)\bnot (?:just|only|merely)\b[^.!?\n]{1,80}?\bbut\b",
     "state the positive claim; nobody made the one being denied"),
    ("contrast", rf"(?i)\bit{_APOS}s not [^.!?\n]{{1,60}}?[,;—–]\s*it{_APOS}s\b",
     "state the positive claim; nobody made the one being denied"),
    ("contrast", rf"\bThat{_APOS}s not [^.!?\n]{{1,60}}\. That{_APOS}s\b",
     "state the positive claim; nobody made the one being denied"),
    ("contrast", rf"(?i)\bthis isn{_APOS}t [^.!?\n]{{1,60}}?[,;—–]\s*it{_APOS}s\b",
     "state the positive claim; nobody made the one being denied"),
    ("negation-run", r"\bNot [^.!?\n]{1,40}\. Not\b",
     "drop the options nobody offered; state the survivor with its evidence"),
    ("negation-run", r"(?i)\bno [\w'’ -]{1,30}, no [\w'’ -]{1,30}, just\b",
     "drop the options nobody offered; state the survivor with its evidence"),
    ("negation-run", r"(?i)\bnot \w+ly, not \w+ly\b",
     "drop the options nobody offered; state the survivor with its evidence"),
    # Later-generation words that are rare in plain professional prose. The
    # common ones on the watch list (robust, enhance, navigate, crucial,
    # practical, quietly) stay out: they fire on ordinary writing.
    ("vocab", r"(?i)\b(?:embark(?:s|ed|ing)? on|beacon of|(?:a )?myriad(?: of)?|a plethora of|is paramount)\b",
     "use the plain word; act only on a cluster, not a single hit"),
    ("vocab", r"(?i)\bdelv(?:e|es|ed|ing)\b",
     "use the plain word; act only on a cluster, not a single hit"),
    ("vocab", r"(?i)\b(?:tapestry|testament to|intricacies|meticulous(?:ly)?)\b",
     "use the plain word; act only on a cluster, not a single hit"),
    ("vocab", r"(?i)\b(?:garner(?:s|ed|ing)?|bolster(?:s|ed|ing)?|foster(?:s|ed|ing)?|interplay"
     r"|multifaceted|holistic)\b",
     "use the plain word; act only on a cluster, not a single hit"),
    ("is-dodge", r"(?i)\b(?:serves|stands|functions|acts|operates) as\b",
     "try is or has"),
    ("is-dodge", r"(?i)\brefers to (?:a|an|the)\b",
     "say what it is: X is ..."),
    ("is-dodge", r"(?i)\b(?:boasts|holds the distinction of)\b",
     "try is or has"),
    ("stock-hook", rf"(?i)\bthat{_APOS}s the whole game\b|\bhere{_APOS}s why that matters\b",
     "delete the frame; a fresher frame is not a fix"),
    ("email-greeting", r"(?i)\bI hope this (?:email|message|note) finds you\b",
     "open on the reason for writing"),
    ("stock-hook", rf"(?i)\bthe real question is\b|\bhere{_APOS}s what that means\b|\bthe part that got me\b",
     "delete the frame; a fresher frame is not a fix"),
    ("scale-adverb", r"(?i)\b(?:quietly|deeply|radically|subtly|silently)\s+"
     r"(?:reshap|transform|redefin|rewrit|revolutioni[sz]|chang|alter|upend|disrupt)\w*",
     "drop the adverb and give the change a measure"),
    ("outlook-section", r"(?i)\bdespite these challenges\b",
     "name the problem, when it arose and who is acting on it"),
    # Case-sensitive on purpose: it targets the stock section heading.
    ("outlook-section", r"\bChallenges and Future\b",
     "name the problem, when it arose and who is acting on it"),

    # unread
    # Reports of obeying the brief ("as instructed, I kept it brief"). Only
    # drafting verbs: "per your request, I've attached the invoice" is honest.
    ("compliance-note", rf"(?i)\b(?:per your request|as (?:you )?requested|as instructed|as asked),"
     rf" I(?:{_APOS}ve| have)? (?:kept|avoided|rewrote|rewritten|shortened|expanded|condensed|simplified"
     r"|toned|made it|focused on|omitted)\b",
     "delete the note about following instructions; the reader never saw them"),

    # elsewhere
    ("analogy-entry", rf"(?i)\bthink of (?:it|this) (?:as|like)\b|\bit{_APOS}s basically an?\b",
     "state the mechanism first; keep at most one analogy"),
    ("flattery", rf"(?i)\bthat{_APOS}s (?:a )?(?:great|excellent|fantastic) point\b",
     "answer; acknowledge specifically or not at all"),
    ("flattery", rf"(?i)\bgreat question\b|\byou{_APOS}re absolutely right\b",
     "answer; acknowledge specifically or not at all"),
]

# Words that cannot head a noun stack. A run of content words with none of
# these in it is a pile of nouns doing a preposition's job.
FUNCTION_WORDS = frozenset("""
a an the this that these those and or but nor so yet for of in on at to from
by with without within into onto over under is are was were be been being am
has have had do does did will would shall should can could may might must not
no if then than as such it its he she they them their his her our your my we
you i us me him there here when where while which who whom whose what how why
each every all any some both few many most other another same per via across
after before between during through upon about against because although since
""".split())

# High-frequency verbs and adverbs that look like nouns to a tokenizer.
# Excluding them costs a few true positives and prevents a lot of false ones.
VERBISH = frozenset("""
need needs make makes take takes use uses using get gets give gives help helps
show shows keep keeps find finds know knows want wants see sees say says go
goes come comes run runs work works build builds add adds set sets put puts
let lets try tries move moves send sends read reads write writes call calls
feel feels look looks stay stays turn turns start starts stop stops leave
leaves means mean pick picks name names state states check checks cut cuts
carry carries hide hides hiding hold holds break breaks bring brings drop
drops treat treats apply applies count counts mark marks note notes
still just only also even more less very too well back off out up down again
always never often once now soon already instead rather quite enough ahead
""".split())

# A noun stack sits inside a noun phrase, so it opens with a determiner or a
# preposition. Requiring that anchor keeps verb phrases out of the results.
NOUN_STACK_ANCHOR = frozenset("""
the a an this that these those each every any our your its their his her my
of for in with to on by from at about across
""".split())

# A real stack is mostly derived nouns. Requiring two of them separates
# 'customer data retention policy update process' from 'at least one concrete
# anchor', which is four plain words in a row and perfectly readable.
NOMINAL_SUFFIX = ("tion", "sion", "ment", "ance", "ence", "ity", "ness",
                  "ship", "ure", "ing", "ism", "ology", "ency", "ancy",
                  "ery", "er", "or", "age")

NOUN_STACK_MIN = 4
NOUN_STACK_MIN_NOMINAL = 2

INLINE_CODE = re.compile(r"`[^`]*`")
MD_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
# Any punctuation ends a run. Without this, a comma list reads as one pile.
PUNCT_BREAK = re.compile(r"[^A-Za-z\s'’-]+")

HEDGE_WORDS = re.compile(
    r"\b(probably|perhaps|maybe|I think|seems?|appears?|arguably|likely|"
    r"unclear|not sure|hypothesis|might|may\b|could be|I suspect|hard to say)\b",
    re.IGNORECASE)

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")

# A list wearing paragraph clothes. The verb has to sit right behind the noun:
# 'The first wall is' is a labelled list item, 'The first one needs a slope' is
# a sentence. Without that anchor the rule eats ordinary ordinal prose.
# \s+ rather than a literal space: this runs over the whole text, where a
# wrapped line puts a newline in the middle of the phrase.
ORDINAL_LEAD = re.compile(
    r"\bThe\s+(first|second|third|fourth|fifth)\s+\w+\s+(is|was|comes|involves)\b")
# The same list, labelled with sentence-initial ordinal adverbs. One alone is
# ordinary (British usage); two distinct ones in a text count with the above.
ORDINAL_ADVERB = re.compile(r"(?:^|(?<=[.!?]\s))(First|Second|Third|Fourth|Fifth)ly,", re.MULTILINE)

# Repeating the opening of a sentence is a device; repeating it three times in
# a row is a machine finding a groove.
ANAPHORA_MIN_RUN = 3

# Word floors for duplicate detection. Short repeats are ordinary — headings,
# list stubs, 'See below.' — so only substantial blocks count as duplication.
DUP_PARA_MIN_WORDS = 15
DUP_SENT_MIN_WORDS = 12

NORMALIZE_STRIP = re.compile(r"[^a-z0-9 ]+")

# An abstract problem-noun welded to a domain word and used as if it were an
# established term. One is usually a real term of art; a cluster is the tell,
# so this reports only when two distinct labels share a text.
CONCEPT_LABEL = re.compile(
    r"\b(?:the\s+)?([a-z][a-z-]{2,})\s+"
    r"(paradox|trap|fallacy|inversion|vacuum|divide|creep|dilemma)\b")

# Terms that fit the shape but are genuinely established. Naming them here is
# cheaper than trying to write a regex that can tell coinage from convention.
CONCEPT_LABEL_ALLOW = frozenset(t.strip() for t in """
scope creep, feature creep, mission creep, requirement creep, requirements creep,
digital divide, great divide, cultural divide, partisan divide, racial divide,
cost fallacy, naturalistic fallacy, logical fallacy, common fallacy, gamblers fallacy,
productivity paradox, fermi paradox, liar paradox, birthday paradox, simpsons paradox,
poverty trap, liquidity trap, value trap, tourist trap, speed trap, death trap,
population inversion, yield inversion, curve inversion, temperature inversion,
power vacuum, security vacuum, policy vacuum, leadership vacuum,
security dilemma, ethical dilemma, moral dilemma, false dilemma, prisoners dilemma,
innovators dilemma, social dilemma
""".split(",") if t.strip())


# Rules each channel legitimately breaks. Suppressed by default; --allow and
# --profile add to this, never subtract. DEBRIS ignores all three.
#
# social — emoji belong to the medium.
# im — a few sentences are too few for the shape notes (length-band, no-short,
#   para-sameness, no-hedge, punch-close) to mean anything; emoji, casual
#   headings and repeated openings are native; people re-paste messages, so
#   duplicate-block fires on nothing worth fixing.
# docs — a procedure is supposed to be uniform. Steady sentence length and
#   matching paragraph shapes are what make steps followable, and a runbook
#   that hedges is a defective runbook. Procedures also enumerate steps
#   (ordinal-paras), open consecutive steps the same way (opener-run), repeat
#   warning blocks on purpose (duplicate-block), and write menu paths and
#   state changes with arrows.
# creative — dashes mark interrupted speech, and the old hook family
#   (candid-pose, stock-hook, announce, drumroll, unveil) and contrast family
#   (contrast, negation-run) fire on things a character can plausibly say, as
#   do self-answer, analogy-entry, imagine and coined-term. Repetition
#   (opener-run) is a deliberate device in verse, not a groove. Vocabulary,
#   promotional and recap rules still apply: those are slop in any genre.
CHANNEL_SUPPRESS = {
    "blog": frozenset(),
    "social": frozenset({"emoji"}),
    "email": frozenset(),
    "im": frozenset({"length-band", "no-short", "para-sameness",
                     "no-hedge", "punch-close",
                     "title-case", "emoji",
                     "opener-run", "ordinal-paras", "duplicate-block"}),
    "docs": frozenset({"length-band", "no-short", "para-sameness",
                       "no-hedge", "punch-close",
                       "opener-run", "ordinal-paras", "duplicate-block",
                       "arrows"}),
    "creative": frozenset({"em-dash", "length-band", "no-short",
                           "no-hedge", "punch-close", "title-case",
                           "candid-pose", "stock-hook", "announce", "drumroll", "unveil",
                           "contrast", "negation-run",
                           "noun-pile", "opener-run", "self-answer",
                           "analogy-entry", "imagine", "coined-term"}),
}


# Every rule id belongs to one reader-experience category; output prints
# "category:rule". --allow takes either form.
CATEGORY = {
    "unread": ("chat-opener", "chat-closer", "help-offer", "cutoff", "search-residue",
               "citation-debris", "placeholder", "compliance-note", "mixed-quotes",
               "duplicate-block"),
    "sold": ("milestone", "credit-parade", "scale-up", "promo", "hype", "imagine"),
    "steered": ("self-answer", "candid-pose", "drumroll", "unveil", "said-obvious",
                "stage-direction",
                "combat-verb", "punch-close"),
    "empty": ("ing-tail", "noting", "connective", "windup", "announce", "recap", "hopeful-close",
              "span", "wordy"),
    "hiding": ("unnamed-source", "actorless", "reading-orders", "verb-as-noun", "noun-pile",
               "coined-term"),
    "heard": ("em-dash", "contrast", "negation-run", "vocab", "is-dodge", "stock-hook",
              "email-greeting",
              "scale-adverb", "outlook-section", "opener-run", "ordinal-paras"),
    "flat": ("length-band", "no-short", "para-sameness", "no-hedge"),
    "elsewhere": ("arrows", "analogy-entry", "flattery", "title-case", "emoji"),
}
RULE_CATEGORY = {rid: cat for cat, rids in CATEGORY.items() for rid in rids}
MIXED_QUOTES_HINT = next(h for rid, _, h in TYPOGRAPHY if rid == "mixed-quotes")

# Ids the engine emits outside the tables: structure notes and the two
# hand-coded checks. Every one of them, and every table id, needs a category.
_ENGINE_IDS = {"noun-pile", "mixed-quotes", "length-band", "no-short", "para-sameness",
               "no-hedge", "punch-close", "opener-run", "ordinal-paras",
               "duplicate-block", "coined-term", "title-case", "emoji"}
_UNCATEGORISED = (_ENGINE_IDS | {r[0] for r in DEBRIS + TYPOGRAPHY + PHRASES}
                  | set().union(*CHANNEL_SUPPRESS.values())) - set(RULE_CATEGORY)
assert not _UNCATEGORISED, f"rule ids without a category: {sorted(_UNCATEGORISED)}"


def qualified(rid):
    return f"{RULE_CATEGORY[rid]}:{rid}"


class UsageError(Exception):
    """A bad --allow value or --profile file. main() reports it and exits 2."""


def resolve_allow(names, source="--allow"):
    """Map rule ids (bare or category-prefixed) to bare rule ids."""
    out = set()
    for name in names:
        bare = name.split(":", 1)[1] if ":" in name else name
        if bare not in RULE_CATEGORY or (":" in name and qualified(bare) != name):
            raise UsageError(f"unknown rule id in {source}: {name}")
        out.add(bare)
    return out


PROFILE_SECTION = re.compile(r"^##\s+Scanner allowances\s*$", re.IGNORECASE)
PROFILE_END = re.compile(r"^#{1,2}\s")
# "- <rule-id>: <evidence>". The id may carry its category prefix, so the id
# ends at the first colon that is followed by a space or the end of the line.
PROFILE_ENTRY = re.compile(r"^\s*[-*]\s+(\S+?):(?:\s|$)")


def profile_allowances(path):
    """Rule ids listed under '## Scanner allowances' in a voice profile."""
    try:
        text = open(path, encoding="utf-8").read()
    except OSError as e:
        raise UsageError(f"cannot read --profile {path}: {e.strerror}")
    names, inside = [], False
    for lineno, line in enumerate(text.splitlines(), 1):
        if PROFILE_SECTION.match(line):
            inside = True
            continue
        if inside and PROFILE_END.match(line):
            break
        if not inside or not line.lstrip().startswith(("-", "*")):
            continue
        m = PROFILE_ENTRY.match(line)
        if not m:
            raise UsageError(f"{path}:{lineno}: expected '- <rule-id>: <evidence>'")
        names.append(m.group(1))
    return resolve_allow(names, source=f"--profile {path}")


FENCE = re.compile(r"^\s*(```|~~~)")


def mask_code_fences(text):
    """Blank fenced code blocks and inline code spans, keeping positions.

    Code is quoted literally: a placeholder or a dash in a sample is not the
    writer's prose, and DEBRIS found there could never be cleared.
    """
    out, fence = [], None
    for line in text.split("\n"):
        m = FENCE.match(line)
        if fence is None and m:
            fence = m.group(1)
            out.append("")
        elif fence is not None:
            if line.strip().startswith(fence):
                fence = None
            out.append("")
        else:
            out.append(INLINE_CODE.sub(lambda m: " " * len(m.group(0)), line))
    return "\n".join(out)


def normalize_block(text):
    """Lowercase, strip punctuation, collapse whitespace — for equality only."""
    return " ".join(NORMALIZE_STRIP.sub(" ", text.lower()).split())


def first_words(sentence, n=2):
    """The first n words, lowercased and stripped, or None if too short."""
    words = normalize_block(sentence).split()
    return " ".join(words[:n]) if len(words) >= n else None


def noun_stack_hits(line):
    """Runs of content words with no function word to join them.

    'the customer data retention policy update process' asks the reader to
    infer every relationship the prepositions would have stated.
    """
    stripped = MD_LINK.sub(r"\1", INLINE_CODE.sub(" ", line))
    out = []
    for segment in PUNCT_BREAK.split(stripped):
        words = segment.split()
        i = 0
        while i < len(words):
            if words[i].lower() not in NOUN_STACK_ANCHOR:
                i += 1
                continue
            run = []
            j = i + 1
            while j < len(words):
                w = words[j].lower().strip("'’-")
                # -ly is an adverb, -ed a participle: neither heads a noun stack.
                if (not w or w in FUNCTION_WORDS or w in VERBISH
                        or w.endswith("ly") or w.endswith("ed")):
                    break
                run.append(words[j])
                j += 1
            nominal = sum(1 for w in run if w.lower().endswith(NOMINAL_SUFFIX))
            if len(run) >= NOUN_STACK_MIN and nominal >= NOUN_STACK_MIN_NOMINAL:
                out.append(" ".join([words[i]] + run))
                i = j
            else:
                i += 1
    return out


def compile_rules():
    rules = []
    for rid, pat, hint in DEBRIS:
        rules.append((rid, "DEBRIS", re.compile(pat), hint))
    for rid, pat, hint in TYPOGRAPHY:
        if pat:
            rules.append((rid, "FLAG", re.compile(pat), hint))
    for rid, pat, hint in PHRASES:
        rules.append((rid, "FLAG", re.compile(pat, re.MULTILINE), hint))
    return rules


def is_prose_line(line):
    s = line.strip()
    if not s or s.startswith(("#", "|", ">", "```", "    ")):
        return False
    return True


def sentences(text):
    out = []
    for para in re.split(r"\n\s*\n", text):
        lines = [l for l in para.splitlines() if is_prose_line(l)]
        if not lines:
            continue
        for s in SENT_SPLIT.split(" ".join(lines)):
            s = s.strip()
            if s:
                out.append(s)
    return out


def paragraphs(text):
    out = []
    for para in re.split(r"\n\s*\n", text):
        lines = [l for l in para.splitlines() if is_prose_line(l)]
        if lines:
            out.append(" ".join(lines))
    return out


def structure_notes(text):
    """Every structural note the text earns. Channel filtering happens in scan()."""
    notes = []
    sents = sentences(text)
    words = sum(len(s.split()) for s in sents)

    # Sentence-length monotony: any window of 5 consecutive sentences whose
    # lengths all sit in a narrow mid band reads machine-regular.
    lengths = [len(s.split()) for s in sents]
    flagged_windows = 0
    for i in range(len(lengths) - 4):
        window = lengths[i:i + 5]
        if max(window) - min(window) <= 5 and all(8 <= n <= 28 for n in window):
            flagged_windows += 1
    if flagged_windows:
        notes.append(("length-band", f"{flagged_windows} window(s) of 5 consecutive "
                      "sentences with near-identical mid-band lengths — vary the rhythm"))

    if lengths and words > 200 and not any(n < 6 for n in lengths):
        notes.append(("no-short", "no sentence under 6 words in the whole "
                      "text — good prose usually has a few"))

    # Paragraph uniformity
    paras = paragraphs(text)
    counts = [len(SENT_SPLIT.split(p)) for p in paras]
    if len(counts) >= 5 and max(counts) - min(counts) <= 1:
        notes.append(("para-sameness", f"all {len(counts)} paragraphs have "
                      f"{min(counts)}–{max(counts)} sentences — pre-computed shape"))

    # Uniform confidence: long text, zero hedges anywhere
    if words > 600 and not HEDGE_WORDS.search(text):
        notes.append(("no-hedge", "no hedge anywhere in a long text — "
                      "confidence should be uneven; put one where the claim is soft"))

    # Aphorism-close heuristic: many paragraphs ending on a short punchy line
    punchy = 0
    for p in paras:
        last = SENT_SPLIT.split(p)[-1].strip()
        if 0 < len(last.split()) <= 7 and "," not in last and last.endswith("."):
            punchy += 1
    if punchy >= 3:
        notes.append(("punch-close", f"{punchy} paragraphs close on a short "
                      "punchy line — budget is one per text"))

    # Anaphora: three or more consecutive sentences opening the same way.
    run_prefix, run_len = None, 0
    for s in sents + [""]:
        prefix = first_words(s)
        if prefix is not None and prefix == run_prefix:
            run_len += 1
            continue
        if run_prefix and run_len >= ANAPHORA_MIN_RUN:
            notes.append(("opener-run", f"{run_len} consecutive sentences open with "
                          f"{run_prefix!r} — vary the opening"))
        run_prefix, run_len = prefix, 1

    # A numbered list rewritten as paragraphs to look like prose.
    ordinals = {m.group(1) for m in ORDINAL_LEAD.finditer(text)}
    ordinals |= {m.group(1).lower() for m in ORDINAL_ADVERB.finditer(text)}
    if len(ordinals) >= 2:
        notes.append(("ordinal-paras", f"{len(ordinals)} ordinal-labelled sentence "
                      "openings — this is a list wearing paragraph clothes"))

    # Verbatim duplication: the same block of text twice in one piece.
    # Paragraphs and sentences are counted in separate passes, because a
    # one-sentence paragraph appears in both lists and counting them together
    # would report every such paragraph as a duplicate of itself. A duplicated
    # paragraph also duplicates its own sentences, so a sentence already inside
    # a reported block is skipped rather than reported a second time.
    reported = []
    for blocks, floor in ((paras, DUP_PARA_MIN_WORDS), (sents, DUP_SENT_MIN_WORDS)):
        counts = {}
        for block in blocks:
            norm = normalize_block(block)
            if len(norm.split()) >= floor:
                counts[norm] = counts.get(norm, 0) + 1
        for norm, count in sorted(counts.items()):
            if count < 2 or any(norm in seen for seen in reported):
                continue
            reported.append(norm)
            excerpt = norm[:60] + ("..." if len(norm) > 60 else "")
            notes.append(("duplicate-block", f"a block appears {count} times "
                          f"verbatim: {excerpt!r}"))

    # Invented concept labels: coined terms used as if already defined.
    labels = set()
    for m in CONCEPT_LABEL.finditer(text.lower()):
        label = f"{m.group(1)} {m.group(2)}"
        if label not in CONCEPT_LABEL_ALLOW:
            labels.add(label)
    if len(labels) >= 2:
        listed = ", ".join(sorted(labels)[:4])
        notes.append(("coined-term", f"{len(labels)} coined concept labels "
                      f"({listed}) — name the thing or make the argument"))

    # Title-case headings
    for m in re.finditer(r"^(#{1,6})\s+(.+)$", text, re.MULTILINE):
        title = m.group(2).strip()
        ws = [w for w in title.split() if w.isalpha()]
        if len(ws) >= 3 and sum(1 for w in ws if w[0].isupper()) / len(ws) > 0.7:
            notes.append(("title-case", f"heading looks Title Cased: {title!r}"))

    if EMOJI.search(text):
        notes.append(("emoji", "emoji present — justified only if the medium demands it"))

    return notes


def scan(text, name, channel, allowed):
    text = mask_code_fences(text)
    rules = compile_rules()
    allowed = set(allowed) | set(CHANNEL_SUPPRESS.get(channel, frozenset()))
    hits = []
    lines = text.splitlines()
    for lineno, line in enumerate(lines, 1):
        is_heading = line.strip().startswith("#")
        if not is_prose_line(line) and not is_heading:
            # still scan headings for phrases; skip code/tables/quotes
            continue
        for rid, sev, rx, hint in rules:
            # DEBRIS is unconditional: no channel and no --allow suppresses it.
            if sev != "DEBRIS" and rid in allowed:
                continue
            para_end = rx.pattern.startswith(PARA_END)
            for m in rx.finditer(line):
                if para_end and (line[m.end():].strip()
                                 or (lineno < len(lines) and lines[lineno].strip())):
                    continue
                hits.append((lineno, sev, rid, m.group(0).strip(), hint))

        # Headings are legitimately noun-dense; only stack-check prose.
        if not is_heading and "noun-pile" not in allowed:
            for stack in noun_stack_hits(line):
                hits.append((lineno, "FLAG", "noun-pile", stack,
                             "add prepositions or a verb to show how the nouns relate"))

    # mixed quotes: text-wide check
    if "mixed-quotes" not in allowed:
        curly = len(re.findall(r"[“”‘’]", text))
        straight = len(re.findall(r'["\']', text))
        if curly and straight:
            hits.append((0, "FLAG", "mixed-quotes",
                         f"{curly} curly / {straight} straight",
                         MIXED_QUOTES_HINT))

    notes = [(rid, msg) for rid, msg in structure_notes(text) if rid not in allowed]

    # Report, deterministically ordered
    hits.sort(key=lambda h: (h[0], h[2], h[3]))
    out = []
    for lineno, sev, rid, match, hint in hits:
        loc = f"{name}:{lineno}" if lineno else name
        out.append(f"{loc}: [{sev}/{qualified(rid)}] {match!r} — {hint}")
    for rid, msg in notes:
        out.append(f"{name}: [NOTE/{qualified(rid)}] {msg}")

    n_debris = sum(1 for h in hits if h[1] == "DEBRIS")
    n_flag = sum(1 for h in hits if h[1] == "FLAG")
    out.append(f"{name}: summary — {n_debris} debris, {n_flag} flags, {len(notes)} structure notes")
    return out, n_debris, n_flag


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", help="files to scan (default: stdin)")
    ap.add_argument("--channel",
                    choices=["blog", "social", "email", "im", "docs", "creative"],
                    default="blog")
    ap.add_argument("--allow", action="append", default=[], metavar="RULE-ID",
                    help="suppress a rule id, bare or category-prefixed (repeatable), "
                         "e.g. --allow em-dash or --allow heard:em-dash")
    ap.add_argument("--profile", metavar="FILE",
                    help="voice profile; the rule ids under its '## Scanner "
                         "allowances' heading are suppressed as if passed to --allow")
    args = ap.parse_args()

    try:
        allowed = resolve_allow(args.allow)
        if args.profile:
            allowed |= profile_allowances(args.profile)
    except UsageError as e:
        ap.error(str(e))
    total_debris = total_flags = 0
    inputs = [(f, open(f, encoding="utf-8").read()) for f in args.files] \
        if args.files else [("<stdin>", sys.stdin.read())]

    for name, text in inputs:
        text = unicodedata.normalize("NFC", text)
        report, n_debris, n_flags = scan(text, name, args.channel, allowed)
        print("\n".join(report))
        total_debris += n_debris
        total_flags += n_flags

    if total_debris:
        sys.exit(2)
    if total_flags:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
