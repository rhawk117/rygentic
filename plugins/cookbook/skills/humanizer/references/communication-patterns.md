# Communication and rhetoric patterns (P20 to P22, P27 to P34)

Chatbot correspondence that leaks into content, plus the rhetorical moves models use to sound authoritative or dramatic.

## P20. Collaborative communication artifacts

Detector: phrases only.

Script matches: `I hope this helps`, `Of course!`, `Certainly!`, `Would you like me to`, `Want me to`, `Should I continue`, `let me know if`, `feel free to ask`, `here is an overview`, `here is a summary`

Read for: `here is a`, `let me know`

Text meant as chatbot correspondence gets pasted as content.

Before:

> Here is an overview of the French Revolution. It began in 1789, when a financial crisis and food shortages led to widespread unrest. I hope this helps! Let me know if you'd like me to expand on any section.

After:

> The French Revolution began in 1789, when a financial crisis and food shortages led to widespread unrest.

## P21. Knowledge-cutoff disclaimers and speculative gap-filling

Detector: phrases only.

Script matches: `as of my last`, `Up to my last training update`, `While specific details are`, `based on available information`, `not publicly available`, `not extensively documented`, `maintains a low profile`, `keeps personal details private`, `prefers to stay out of the spotlight`, `likely grew up`, `it is believed that`

Read for: `likely studied`, `likely began`

Two related tells. Older models leave hard knowledge-cutoff disclaimers in the text. And when a model can't find a source, it writes a paragraph about not finding one, then invents plausible filler to cover the gap. For a private person the guess almost always lands on the same stock phrases ("maintains a low profile", "keeps personal details private"), none of it sourced. Say what isn't known, or cut the sentence; don't dress a guess up as fact.

Before (cutoff disclaimer):

> While specific details about the company's founding are not extensively documented in readily available sources, it appears to have been established sometime in the 1990s.

After:

> The company's founding date is not documented in the available sources.

Or cut the sentence. State a date only if a source provides one.

Before (speculative gap-fill):

> Information about her early life is not publicly available, suggesting she maintains a low profile and keeps personal details private. She likely grew up in a middle-class household, which shaped her later interest in education reform.

After:

> Her early life is not documented in the available sources.

Or omit the section.

## P22. Sycophantic or servile tone

Detector: phrases only.

Overly positive, people-pleasing language.

Before:

> Great question! You're absolutely right that this is a complex topic. That's an excellent point about the economic factors.

After:

> The economic factors you mentioned are relevant here.

## P27. Persuasive authority tropes

Detector: phrases only (`fundamentally` is excluded as too common).

Script matches: `The real question is`, `at its core`, `in reality`, `what really matters`, `the deeper issue`, `the heart of the matter`

Read for: `fundamentally`

LLMs use these phrases to pretend they are cutting through noise to some deeper truth, when the sentence that follows usually restates an ordinary point with extra ceremony.

Before:

> The real question is whether teams can adapt. At its core, what really matters is organizational readiness.

After:

> The question is whether teams can adapt. That mostly depends on whether the organization is ready to change its habits.

## P28. Signposting and announcements

Detector: phrases only.

Script matches: `Let's dive in`, `let's explore`, `let's break this down`, `let's take a closer look`, `here's what you need to know`, `now let's look at`, `without further ado`

LLMs announce what they are about to do instead of doing it. The meta-commentary slows the writing down and gives it a tutorial-script feel.

Before:

> Let's dive into how caching works in Next.js. Here's what you need to know. Next.js caches data at several layers, including request memoization, the data cache, and the router cache.

After:

> Next.js caches data at several layers, including request memoization, the data cache, and the router cache.

## P29. Fragmented headers

Detector: yes (a heading, then a paragraph of one sentence with at most five words, then more text). Whether a longer one-line paragraph restates its heading needs a read.

A heading followed by a one-line paragraph that restates the heading before the real content begins. It is a rhetorical warm-up that adds nothing.

Before:

> ## Performance
>
> Speed matters.
>
> When users hit a slow page, they leave.

After:

> ## Performance
>
> When users hit a slow page, they leave.

## P30. Diff-anchored writing

Detector: phrases only. Ignore the hits in a changelog, release notes or a migration guide.

Script matches: `was added to replace`, `has been updated to support`, `instead of the old implementation`, `the previous approach`, `now uses`

Read for: `no longer`, `used to`, `we changed`

Documentation or comments written as if narrating a change rather than describing the thing as it is. Unless the document is inherently version-scoped (changelogs, release notes, migration guides), it should read coherently without knowing what changed in the last commit.

Before:

> This function was added to replace the previous approach of iterating through all items, which was O(n²). It now uses a hash map, so lookups are O(1).

After:

> This function looks items up in a hash map, so lookups are O(1). Iterating through all items would be O(n²).

## P31. Manufactured punchlines and staccato drama

Detector: runs only (three or more sentences in a row with at most six words each, or two fragments in a row that open with "No"). Quotable closers need a read.

LLMs make every sentence land like a quotable closer, then stack short declarative fragments to manufacture drama. A single short sentence for emphasis is fine; a run of them sounds engineered.

Before:

> Then AlphaEvolve arrived. It had no preference for symmetry. No aesthetic prior. No nostalgia for human taste. The old rules were gone.

After:

> AlphaEvolve changed the search because it did not favor symmetry or human-looking designs. That made some of the older assumptions less useful.

## P32. Aphorism formulas

Detector: phrases only.

Script matches: `is the language of`, `is the currency of`, `is the architecture of`, `is the backbone of`, `becomes a trap`, `is not a tool but a mirror`

Read for: `X is the Y of Z`

LLMs turn ordinary claims into reusable aphorisms that sound deep without adding precision. Replace the formula with the concrete claim it gestures at.

Before:

> Symmetry is the language of trust. Efficiency becomes a trap when teams forget the human layer.

After:

> Symmetric layouts often feel more predictable to users. Teams can over-optimize workflows and miss how people actually use them.

## P33. Conversational rhetorical openers

Detector: yes, at sentence start only.

Script matches: `Honestly?`, `Look,`, `Here's the thing.`, `The thing is,`, `Let's be honest.`, `Real talk.`

These count when used as standalone hooks or fake-candid pauses before an ordinary point.

The tell is the theatrical pause-and-reveal: a one-word question or aside, then the "real" answer. A person being honest usually just says the thing.

Before:

> Is it worth the price? Honestly? It depends on how often you'll use it.

After:

> Whether it's worth the price depends on how often you'll use it.

## P34. Chatbot leftovers

Detector: yes. It also reads link targets, which the other rules skip.

Script matches: `As an AI language model`, `[Your Name]`, `[insert link here]`, `2025-XX-XX`, `INSERT_SOURCE_URL`, `PASTE_VIDEO_URL_HERE`, `oaicite`, `contentReference`, `turn0search0`, `[cite_start]`, `utm_source=chatgpt.com`, `referrer=grok.com`

Refusals, unfilled placeholders, broken citation markup and tracking parameters show that text was pasted from a chatbot. Remove the markup, the refusal and the tracking parameter. A placeholder stands for a missing fact, so ask the user for the value or cut the sentence. In a template, placeholders belong there and the hit is a false positive.

Before:

> As an AI language model, I can't verify this, but the mill closed in 1987 :contentReference[oaicite:0]{index=0}. See [the archive](https://example.org/mill?utm_source=chatgpt.com) or write to [Your Name].

After:

> The mill closed in 1987. See [the archive](https://example.org/mill).

The disclaimer said the date was unverified, so tell the user that when you report the change.
