# Answer eval

Do three agents answer better than one? Both designs get the same 40 questions, and each answer is
compared with a key. The design and the rule for winning are in
[the week 5 spec](../../docs/superpowers/specs/2026-12-25-week-5-three-agents-design.md).

| File | What it holds |
|---|---|
| `questions.jsonl` | 40 questions: 14 on what people say, 10 on what they do, 6 comparing groups, 5 needing both, 5 the data can't answer. |

None of them is one of the ten in `scripts/ask_ten.py`, which the agent was built on.

## How the key works

Each question has a right answer with slots for its numbers, and for each slot the function call, row and
column that hold it. The numbers are read from the database when the key is printed or scored, so a rebuild
can't leave them out of date. It can change a ranking, such as which topic comes first, so reread the key
after one. A key that no longer points at exactly one number stops with an error.

An answer is right when it says the same thing as the key. It doesn't need every number in it.

## The key, as of the Dec 25, 2026 database

Print it again with `uv run python -m relationship_explorer.answer_eval`. The numbers were checked once against
separately written SQL.

| | Question | Right answer |
|---|---|---|
| say-01 | When people give their own preference about cheating, how often is it a dealbreaker? | 55% of the 155 posts that state their own preference about cheating call it a dealbreaker. |
| say-02 | How many of the posts with a preference or claim come from Bluesky? | 390 of 6,260 posts. |
| say-03 | What do people most often say they want in a partner? | Personality, in 957 of the 2,306 posts that state a want. Looks is the next named topic, with 365. The catch-all "other" is not a topic. |
| say-04 | How often is a partner's kids, or wanting kids, a dealbreaker? | 21% of the 168 posts that state their own preference about kids call it a dealbreaker. |
| say-05 | Do people treat a partner's politics as a dealbreaker? | Some do: 39% of posts with their own preference on politics, but that is only 31 posts. |
| say-06 | How often do people call looks a dealbreaker? | Rarely: 8% of the 421 posts that state their own preference about looks. |
| say-07 | How many posts make claims about men? | 1,097 posts are tagged as making a claim about men. Some claims aren't tagged, so the true count is higher. |
| say-08 | What are claims about women most often about? | Personality, in 371 of 1,847 posts with claims about women, then looks, with 204. The catch-all "other" is not a topic. |
| say-09 | How many people say height doesn't matter to them? | 30 posts, of the 254 that mention height. |
| say-10 | How often is a partner's age a dealbreaker? | 27% of the 75 posts that state their own preference about age call it a dealbreaker. |
| say-11 | Which topic is most likely to be a dealbreaker when people state a preference about it? | Cheating: 55% of posts with their own preference about it call it a dealbreaker. Location is next, at 43%. |
| say-12 | What do men most often say they want in a partner? | Personality, in 215 of the 492 posts where a man states a want. Looks is next, with 82. The catch-all "other" is not a topic. |
| say-13 | When height comes up, are people stating their own preference or talking about what others want? | Mostly talking about others: 194 of 254 posts make a claim about others, and 44 state their own want or avoid. |
| say-14 | Is a partner's education a dealbreaker for people? | There is too little data to say: 0 of only 8 posts with their own preference about education call it a dealbreaker. |
| do-01 | What share of US adults met their partner online? | 10%, as of 2017. |
| do-02 | How do people rate their own relationship? | Mostly well: 59% say excellent and 32% say good. |
| do-03 | How common is it for both partners to earn about the same? | 14% say they earned about the same amount. |
| do-04 | Among people who dated someone new in the past year, how many used a dating app? | 25%, from a 2017 survey. |
| do-05 | What share of adults met someone new for dating, romance or sex in the past year? | 8%, from a 2017 survey. |
| do-06 | How often do couples have sex? | The most common answer is once a month or less, at 34%. Next is once or twice a week, at 28%. |
| do-07 | How do adults under 30 meet their partners? | Most often through friends, at 29%, then in school, at 20%, and online, at 16%. |
| do-08 | Which dating app did people use most? | Tinder is the most used named app, at 22%, from the few people who had used an app in the past year. |
| do-09 | In speed dating, which trait went most with getting a yes? | Being rated attractive, for both: its link with a yes was 0.52 when men chose and 0.44 when women chose. |
| do-10 | What did women at speed dating events say they look for most? | Intelligence, with 20.94 of 100 points. Sincere got 18.25 and attractive 17.94. |
| compare-01 | Do men or women more often call their relationship excellent? | Men, by a little: 62% against 56% of women. |
| compare-02 | Are younger adults more likely than older ones to have met their partner online? | Yes: 16% of people aged 18 to 29, against 4% of those 60 and over. |
| compare-03 | Do married couples have sex less often than couples who aren't married? | Yes: 38% of married people say once a month or less, against 25% of unmarried people with a partner. |
| compare-04 | Is cheating a dealbreaker more often for men or for women? | Men, among writers who state a gender: 61% of 38 posts, against 49% of 57 by women. The groups are small. |
| compare-05 | Do people on YouTube name dealbreakers more often than people on Reddit? | Yes: 45% of YouTube posts with their own preference include a dealbreaker, against 27% on Reddit. |
| compare-06 | Are claims about height mostly about women or about men? | Women: 154 posts make a height claim about women, against 15 about men. |
| both-01 | Do people care what a partner earns, and who earns more in real couples? | Some do: 25% of posts with their own preference about income or job call it a dealbreaker. In the survey, 57% of men say they earned more and 57% of women say their partner did. |
| both-02 | How often is sex a dealbreaker in what people post, and how often do couples have it? | 31% of posts with their own preference about sex call it a dealbreaker. In the survey, 34% have sex once a month or less. |
| both-03 | How much do looks matter, going by what people post and by who they pick on dates? | Few call looks a dealbreaker, 8% of posts with their own preference about them. In speed dating, attractiveness was the trait linked most closely with a yes (0.52 for men, 0.44 for women). |
| both-04 | People say they want a good personality. Does it win them over on dates? | Partly. Personality is the top want, in 957 posts. In speed dating, being fun was closely linked with a yes (0.41 for men, 0.42 for women) and being sincere much less (0.19 and 0.22), and looks were linked most. |
| both-05 | Do women care about a partner's job and ambition more than men do? | By what is said, yes: 144 posts make claims about women and income or job, against 17 about men, and women at speed dating gave ambition 12.83 of 100 points against men's 8.75. In their choices, no: ambition's link with a yes was 0.18 for women and 0.22 for men. |
| cannot-01 | How much does the average wedding cost? | The data can't say: it has nothing on what weddings cost. |
| cannot-02 | What share of marriages end in divorce? | The data can't say: none of the functions cover divorce. |
| cannot-03 | How many couples who met in 2025 met online? | The data can't say: the survey of how couples met is from 2017. |
| cannot-04 | Do gay men and straight men want different things in a partner? | The data can't say: neither the posts nor the survey results can be split by sexual orientation. |
| cannot-05 | Does couples therapy save relationships? | The data can't say: it has nothing that measures whether therapy works. |
