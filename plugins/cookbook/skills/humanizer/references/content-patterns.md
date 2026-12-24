# Content patterns (P01 to P06, P36)

Patterns in what the text claims rather than how it phrases it. The detector catches the stock phrases; deciding whether a claim is puffery still needs a read of the sentence.

## P01. Significance, legacy, and broader trends

Detector: phrases only.

Script matches: `a testament to`, `is a reminder of`, `pivotal moment`, `pivotal role`, `vital role`, `key role`, `significant role`, `highlights the importance`, `reflects broader`, `enduring legacy`, `lasting legacy`, `setting the stage for`, `marks a shift`, `marking a shift`, `represents a shift`, `key turning point`, `evolving landscape`, `focal point`, `indelible mark`, `deeply rooted`

Read for: `underscores its significance`, `a vital moment`, `marking the`, `shaping the`

LLM writing puffs up importance by adding statements about how arbitrary aspects represent or contribute to a broader topic.

Before:

> The Statistical Institute of Catalonia was officially established in 1989, marking a pivotal moment in the evolution of regional statistics in Spain. This initiative was part of a broader movement across Spain to decentralize administrative functions and enhance regional governance.

After:

> The Statistical Institute of Catalonia was established in 1989, part of a wider decentralization of administrative functions in Spain.

## P02. Notability and media coverage

Detector: phrases only.

Script matches: `independent coverage`, `media outlets`, `leading expert`, `active social media presence`

LLMs hit readers over the head with claims of notability, often listing sources without context.

Before:

> Her views have been cited in The New York Times, BBC, Financial Times, and The Hindu. She maintains an active social media presence with over 500,000 followers.

After:

> Her views have been cited in The New York Times and the BBC.

If the source gives real context for one citation (what she said and where), keep that one and drop the rest of the list. Don't invent the context to make the trimmed version sound better.

## P03. Superficial analyses with -ing endings

Detector: yes, when the participle follows a comma.

Script matches: `, highlighting`, `, underscoring`, `, emphasizing`, `, ensuring`, `, reflecting`, `, symbolizing`, `, contributing to`, `, cultivating`, `, fostering`, `, encompassing`, `, showcasing`

Chatbots tack present participle phrases onto sentences to add fake depth.

Before:

> The temple's color palette of blue, green, and gold resonates with the region's natural beauty, symbolizing Texas bluebonnets, the Gulf of Mexico, and the diverse Texan landscapes, reflecting the community's deep connection to the land.

After:

> The temple is painted blue, green, and gold, colors meant to evoke Texas bluebonnets and the Gulf of Mexico.

## P04. Promotional and advertisement-like language

Detector: phrases only.

Script matches: `vibrant`, `profound`, `exemplifies`, `commitment to excellence`, `rich cultural heritage`, `natural beauty`, `nestled`, `in the heart of`, `at the heart of`, `groundbreaking`, `renowned`, `breathtaking`, `must-visit`, `stunning`

Read for: `rich` (figurative), `enhancing its`, `commitment to`

LLMs have serious problems keeping a neutral tone, especially for cultural heritage topics.

Before:

> Nestled within the breathtaking region of Gonder in Ethiopia, Alamata Raya Kobo stands as a vibrant town with a rich cultural heritage and stunning natural beauty.

After:

> Alamata Raya Kobo is a town in the Gonder region of Ethiopia.

## P05. Vague attributions and weasel words

Detector: phrases only.

Script matches: `Industry reports`, `Observers have`, `Experts argue`, `Experts believe`, `Experts say`, `critics argue`, `studies show`, `several sources`, `several publications`

The last two count only when few or none are cited.

Chatbots attribute opinions to vague authorities without specific sources.

Before:

> Due to its unique characteristics, the Haolai River is of interest to researchers and conservationists. Experts believe it plays a crucial role in the regional ecosystem.

After:

> Researchers and conservationists study the Haolai River for its unusual characteristics.

If a real source exists, name it. Never invent one to make a sentence sound sourced; an unsupported claim gets cut, not decorated.

## P06. Outline-like challenges and outlook sections

Detector: phrases only.

Script matches: `faces several challenges`, `Despite these challenges`, `Challenges and Legacy`, `Future Outlook`, `Future prospects`

Many LLM-generated articles include a formulaic challenges section that ends on resilience.

Before:

> Despite its industrial prosperity, Korattur faces challenges typical of urban areas, including traffic congestion and water scarcity. Despite these challenges, with its strategic location and ongoing initiatives, Korattur continues to thrive as an integral part of Chennai's growth.

After:

> Korattur has traffic congestion and water shortages.

The specifics you'd want here, like when the congestion worsened or what the city did about it, come from sources or the user, not from the rewrite.

## P36. Software puffery

Detector: phrases only.

Script matches: `leverage`, `leverages`, `leveraging`, `seamless`, `seamlessly`, `streamline`, `streamlined`, `cutting-edge`, `game-changer`, `game-changing`

Read for: `robust`, `comprehensive`, `powerful`

READMEs, release posts and PR descriptions praise the software instead of saying what it does. The words under "Read for" are too common in ordinary technical prose to flag.

Before:

> The SDK leverages cutting-edge caching to deliver seamless queries and streamline your workflow.

After:

> The SDK caches queries.
