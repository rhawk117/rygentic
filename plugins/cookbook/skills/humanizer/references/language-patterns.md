# Language and grammar patterns (P07 to P13)

Word choice and sentence construction. All but P11 have detector rules, and P10 is advisory: it never counts toward a cluster.

## P07. Overused AI vocabulary

Detector: yes, with inflections, minus the noisiest words (see reference.md).

Script matches: `additionally`, `align with`, `crucial`, `delve`, `delved`, `emphasizing`, `enduring`, `enhance`, `enhanced`, `fostering`, `garner`, `interplay`, `intricate`, `intricacies`, `landscape`, `showcase`, `tapestry`, `underscore`

Read for: `actually`, `highlight` (verb), `key` (adjective), `pivotal`, `testament`, `valuable`

`landscape` and `tapestry` count only as abstract nouns. The script reports `vibrant` under P04, and `a testament to` and `pivotal role` under P01.

These words appear far more often in post-2023 text, and they tend to co-occur.

Before:

> Additionally, a distinctive feature of Somali cuisine is the incorporation of camel meat. An enduring testament to Italian colonial influence is the widespread adoption of pasta in the local culinary landscape, showcasing how these dishes have integrated into the traditional diet.

After:

> Somali cuisine also includes camel meat. Pasta, adopted under Italian colonial influence, is now a common part of the diet.

## P08. Copula avoidance

Detector: yes.

Script matches: `serves as`, `stands as`, `marks a`, `represents a`, `boasts`, `features a`, `offers a`

A literal use is fine: in "each line represents a commit" the verb is the plainest one.

LLMs substitute elaborate constructions for a plain "is", "are" or "has".

Before:

> Gallery 825 serves as LAAA's exhibition space for contemporary art. The gallery features four separate spaces and boasts over 3,000 square feet.

After:

> Gallery 825 is LAAA's exhibition space for contemporary art. The gallery has four separate spaces and more than 3,000 square feet.

## P09. Negative parallelisms and tailing negations

Detector: yes.

Script matches: `not just a song but`, `it's not about`, `this isn't a tool, it's`, `it's not a bug. It's`, `doesn't just run, it`, `, no guessing`, `, no wasted motion.`

Read for: `should be treated as X rather than Y`

Constructions like "Not only...but..." or "It's not just about..., it's..." are overused, also when they are split over two sentences. So are clipped tailing-negation fragments such as "no guessing" or "no wasted motion" tacked onto the end of a sentence instead of written as a real clause.

Before:

> It's not just about the beat riding under the vocals; it's part of the aggression and atmosphere. It's not merely a song, it's a statement.

After:

> The heavy beat adds to the aggressive tone.

Before (tailing negation):

> The options come from the selected item, no guessing.

After:

> The options come from the selected item without forcing the user to guess.

## P10. Rule of three overuse

Detector: advisory, when one paragraph holds two or more triplets. Triplets are everywhere in ordinary prose; judge by whether the third item earns its place.

LLMs force ideas into groups of three to appear comprehensive.

Before:

> The event features keynote sessions, panel discussions, and networking opportunities. Attendees can expect innovation, inspiration, and industry insights.

After:

> The event includes keynotes and panels. There's also time for networking.

## P11. Elegant variation (synonym cycling)

Detector: no.

Repetition penalties push models into cycling synonyms for the same referent.

Before:

> The protagonist faces many challenges. The main character must overcome obstacles. The central figure eventually triumphs. The hero returns home.

After:

> The protagonist faces many challenges but eventually triumphs and returns home.

## P12. False ranges

Detector: two ranges in a row only ("from A to B, from C to D"). Whether X and Y sit on a real scale is a semantic question, so read single ranges yourself.

LLMs use "from X to Y" constructions where X and Y aren't on a meaningful scale.

Before:

> Our journey through the universe has taken us from the singularity of the Big Bang to the grand cosmic web, from the birth and death of stars to the enigmatic dance of dark matter.

After:

> We have covered the Big Bang, the cosmic web, the life and death of stars, and dark matter.

## P13. Passive voice and subjectless fragments

Detector: subjectless "No X needed" fragments only. Passive voice needs a reader.

LLMs hide the actor or drop the subject entirely with lines like "No configuration file needed" or "The results are preserved automatically." Rewrite these when active voice makes the sentence clearer and more direct.

Before:

> No configuration file needed. The results are preserved automatically.

After:

> You do not need a configuration file. The system preserves the results automatically.
