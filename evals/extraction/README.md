# Extraction eval

Does a model pull the right preferences out of a post? Each model's rows are
compared with hand labels on the same posts. The labels come first, so the score
measures the model against people, not against another model.

| File | What it holds |
|---|---|
| `sample.jsonl` | The 150 posts: a key per post (a hash of its `post_id`), its platform, whether the keyword filter flagged it, its split and its weight. No post text. |
| `labels.jsonl` | The hand labels, one row per post. No post text: quotes are character offsets. |
| `reddit_sample.jsonl` | The 7,500 Reddit posts of the week 4 batch, 750 a year from 2017 to 2026: a key per post, its year and its split. No post text. |
| `reddit_labels.jsonl` | The hand labels for the 50 Reddit posts in the `reddit-labels` split, in the same format as `labels.jsonl`. |
| `README.md` | This file, and the labeling guide below. The extraction prompt is built from the guide, so people and models follow the same rules. |
| `label.html` | The labeling page, served by `scripts/label_extraction_server.py`. |

## How the 150 posts were drawn

`scripts/sample_extraction_set.py` draws 150 YouTube comments and Bluesky posts with
a fixed seed. 50 are for tuning the prompt and 100 are for the final score. Both
splits follow the corpus's platform mix: 62% YouTube, 38% Bluesky.

Only about 1 random post in 8 states a preference. Most are reactions ("love this
channel") or Bluesky posts that mention a partner in passing. 100 random posts
would hold about 12 preferences, too few to tell models apart. So 70% of each
split comes from the 2,570 posts (22%) that a keyword filter flags, and 30% from
the rest. The filter is `FLAG_PATTERN` in `src/relationship_explorer/extraction_eval.py`
and matches words like "dealbreaker", "won't date", "tall" and "body count".

Each post carries a weight: the number of posts of its kind (platform, and
flagged or not) that it stands for. For example, a flagged test comment from
YouTube stands for 29 posts, and an unflagged one for 309. Weighted scores
describe every post. Unweighted scores describe the sample.

Prompt work reads only the 50 tuning posts. Some test posts have been seen anyway: 2
in an earlier draw that was discarded, while this guide was being written; 1 while
testing the labeling page; and a few words each of 14 that a separate review session
flagged, shown in its summary. None is used as an example here or in the prompt.

### The 50 Reddit posts

The 150 posts hold no Reddit, so 50 more measure the model there. `scripts/sample_reddit_batch.py`
draws the batch with a fixed seed, leaving out r/Tinder and r/hingeapp, and sets aside
5 posts a year. They're ordinary posts: the keyword filter plays no part, and every
weight is 1. None comes from the pilot run, whose rows had been read. They only score
the model, and no prompt is tuned on them.

Label them with `scripts/label_extraction_server.py --set reddit` (http://127.0.0.1:8003), and
score them with `scripts/score_extraction.py --set reddit-labels`.

## How to label

```
uv run python scripts/label_extraction_server.py
```

Open http://127.0.0.1:8001. The server reads post text from the local DB and listens
on this machine only. Every save rewrites `labels.jsonl`, so you can stop at any time
and pick up where you left off.

Every post opens with draft labels from Claude Opus 5.5 at max effort, made with the
same prompt the compared models get. Check every card: fix it, remove it, or add
what it missed, then save. A post with no cards is one where Opus found nothing;
check that too. The 50 tuning posts come first, then the 100 test posts.

Opus isn't one of the models compared, and the scorer leaves its run out. But the
labels start from its answers, so the test score measures agreement with Opus as
corrected by hand. See DESIGN.md for what that means for the comparison.

Each card is one quote: fix its topics, stance and dealbreaker, or remove it. To add a
quote, select the whole thought in the post (usually the sentence); a card appears, and
you pick its topics and stance. `n` saves "no preference" and moves on, `s` saves and moves on, `←` and `→`
move without saving (edits stay until you save), and `u` jumps to the next unlabeled
post. In a dropdown, `Esc` gives the keys back, and `⌘↵` saves from anywhere.

## Labeling guide

Give a post one row for each preference or claim it **states outright**. Most
posts get none. Label what the words say, not what you'd infer.

### Topic: what it's about

| Topic | Covers | Example |
|---|---|---|
| `height` | how tall someone is | "He has to be taller than me in heels" |
| `age` | age, age gaps | "Nobody more than five years older" |
| `looks` | face, attractiveness, style, makeup, hair | "Way prettier without the makeup" |
| `fitness` | body, weight, working out | "She needs to take the gym seriously" |
| `race_or_ethnicity` | race, ethnicity, nationality | "I'd only marry a Korean girl" |
| `income_or_job` | what someone earns or does for work, being a provider | "Six figures or don't bother" |
| `money` | who pays, splitting costs, debt, spending | "The man should pay on the first date" |
| `education` | degrees, schooling | "Needs a college degree" |
| `religion` | faith, practice | "Has to go to church with me" |
| `politics` | political views, feminism | "No Trump supporters" |
| `kids` | wanting children, already having them | "Not dating single moms" |
| `location` | where someone lives, distance, living situation | "No long distance" |
| `personality` | character, values, behavior, humor, intelligence, respect | "Rudeness to waiters is an instant no" |
| `sex` | sexual history ("body count"), virginity, sex life | "Body count matters to me" |
| `chores` | housework, cooking, childcare | "She should know how to cook" |
| `cheating` | infidelity, loyalty | "Cheat once and I'm gone" |
| `other` | anything else about partners or dating: marriage itself, monogamy, smoking, ghosting, walking away | "I'm done with marriage" |

### Stance: which way it points

| Stance | Means | Example |
|---|---|---|
| `wants` | the speaker's own preference, said positively | "He has to be over six foot" |
| `avoids` | the speaker's own preference, said negatively | "I won't date anyone under 5'10" |
| `indifferent` | the speaker says it doesn't matter to them | "Height doesn't matter to me" |
| `claims` | what other people want or do in dating, including a person in the video | "Women only swipe on tall guys" |

- **The wording decides between wants and avoids.** "Must be tall" is wants, and
  "no short guys" is avoids. Don't turn one into the other.
- **Advice and "should" about partners count as the speaker's own.** "A partner
  with debt isn't a red flag" is indifferent, on money. "A man should pay" is wants.
- **What one particular other person wants is a claim.** That covers a friend, an
  ex, or the woman in the video ("She wants a man who earns triple what she does"),
  also when the post quotes her own words.
- **A claim doesn't need the word "want".** What people choose, end up with or do
  in dating is a claim too: "Once men have options, looks win every time" is a
  claim on looks.
- **Experience counts as evidence.** What the speaker says others wanted or did
  with them in dating is a claim: "I'm bald and women still ask me out" is a
  claim on looks. The speaker describing their own traits, life or luck is not a
  claim, even when it hints at one: "I'm 5'7 and married" is no preference.
- **Liking someone for a trait is a preference for that trait.** Saying you like,
  prefer or are drawn to a person because of how they look or act is wants on
  that topic: "The guy with glasses is way more my type" is wants on looks. Plain
  praise with no pull toward the person, like "She's gorgeous", is no preference.
- **A story counts when it says why someone was chosen or left.** "I dumped him
  because he lied constantly" is avoids, on personality.

### Dealbreaker: wants and avoids only

- **yes:** a refusal or a hard rule. Signs: must, has to, need, only, never,
  won't date, no X, dealbreaker, non-negotiable, ended it over.
- **no:** a softer wish. Signs: prefer, ideally, would be nice, a bonus, my type,
  I like.
- Plain "I want X" with neither kind of word: **no**.
- "Red flag" on its own: **no**, unless they say they'd leave over it.
- Indifferent and claims leave it empty.

### Speaker gender and age

Fill these in only when the post says them about the speaker: "as a woman",
"(28F)", "I'm a 40-year-old guy". Never guess from writing style, the topic, or who
they date: "my boyfriend" doesn't tell you the speaker is a woman. Gender is
`woman`, `man` or `nonbinary`.

### Quote

The quote is the shortest **complete thought** that shows the preference on its
own: who wants, avoids or claims what. That's usually the whole sentence. The app
shows quotes as evidence, so a reader must understand one without the rest of the
post: "pays 90% of the bills" alone doesn't say who pays or who wants it. Copy
the words as written: don't fix spelling or join pieces from different places.

### One topic per row

Each row has one topic. A thought that covers several topics becomes several rows
that share the same quote, one per topic.

### One row per topic and stance

If a post makes the same point twice, keep one row with the clearest quote. But
a sentence can make two different points on one topic, and then it's two rows:
"I only date nurses, but nurses only date doctors" is wants and claims on
income_or_job.

### No preference

A post states no preference when it's:

- a reaction, praise or an insult: "Love this channel", "She's delusional 😂";
- agreement with nothing more: "Facts 💯", "He's so right";
- a question: "Is 5'9 too short?";
- a description of someone: "The tall one is so arrogant";
- about the speaker, with no preference: "I'm 5'7 and married";
- dating words used outside dating: a game's bug "isn't a dealbreaker", a
  politician's "red flags", "cheating" at cards, a friend's red flags;
- a partner mentioned in passing: "watching the game with my wife".

The video title tells you who "she" or "he" is. But agreeing with the video isn't
a preference on its own.

### Worked examples

**"As a 31F I need a man who's at least 6ft. Bonus if he cooks."**

| topic | stance | dealbreaker | gender | age | quote |
|---|---|---|---|---|---|
| height | wants | yes | woman | 31 | As a 31F I need a man who's at least 6ft. |
| chores | wants | no | woman | 31 | Bonus if he cooks. |

**"Not dating smokers, period."**

| topic | stance | dealbreaker | quote |
|---|---|---|---|
| other | avoids | yes | Not dating smokers, period. |

**"Honestly his job doesn't matter to me, I just want someone kind."**

| topic | stance | dealbreaker | quote |
|---|---|---|---|
| income_or_job | indifferent | | Honestly his job doesn't matter to me, I just want someone kind. |
| personality | wants | no | Honestly his job doesn't matter to me, I just want someone kind. |

Both rows share the sentence, because each half needs the other to read right.

**"Women say height doesn't matter then filter out everyone under 6ft 😂"**

| topic | stance | dealbreaker | quote |
|---|---|---|---|
| height | claims | | Women say height doesn't matter then filter out everyone under 6ft 😂 |

This is one row: both halves are claims about height.

**"Women want a man who earns double what they do, cooks every night and still pays for every date."**

| topic | stance | dealbreaker | quote |
|---|---|---|---|
| income_or_job | claims | | Women want a man who earns double what they do, cooks every night and still pays for every date. |
| chores | claims | | (the same sentence) |
| money | claims | | (the same sentence) |

One thought, three topics: three rows with one quote.

**"This guy is so right 💯"**

No preference.

## Label format

One JSON object per line in `labels.jsonl`:

```json
{"key": "3f9c2a7b1e0d4c58", "split": "tune", "preferences": [
  {"topic": "height", "stance": "wants", "dealbreaker": true, "speaker_gender": "woman",
   "speaker_age": 31, "start": 10, "end": 41}
]}
```

`start` and `end` are character offsets of the quote in the post's text, as
Python counts them. A post with no preference has `"preferences": []`.

## How it's scored

```bash
uv run python scripts/score_extraction.py --set tune                          # every model, tuning posts
uv run python scripts/score_extraction.py --set tune --diff claude-haiku-5-5  # one model's mistakes, with quotes
uv run python scripts/score_extraction.py --set test                          # once per model, at the end
```

A model's row matches a labeled row when both have the same topic and stance in the
same post. The headline is **F1** over the 100 test posts, which balances
**precision** (the share of the model's rows that match one of yours) and **recall**
(the share of yours it found). A post the model never answered counts as predicting
nothing. The other columns:

| Column | What it measures |
|---|---|
| F1 (w) | F1 with each post counted as the posts it stands for in the corpus (see the weights above) |
| topic F1 | F1 ignoring stance: did it find the right topics at all |
| none ok | Of the posts you labeled "no preference", the share where the model found nothing |
| dealbr. | Of matched wants and avoids you gave a dealbreaker, the share where the model agrees |
| quote | Of matched rows, the share whose quotes overlap yours by at least half |
| rejected | Rows the model gave that failed checks (quote not in the post, a repeated topic and stance), as a share of all it gave |
| $/1k posts, s/batch | Cost per 1,000 posts, and seconds per request (20 posts for Claude models, 1 for Qwen) |

Below the table, each F1 gets a 95% range from 2,000 resamples of the posts, and
each model's gap to the best F1 on the same resamples. A model whose gap range stays
below zero is **clearly behind** the best; otherwise the two are within noise of each
other. On 100 test posts a range is about ±0.1 wide, so small gaps settle nothing.

`--diff` refuses the test set: prompt work reads only tuning posts.

### The fresh check

The eval posts lean toward ones with preference keywords, so their precision says
little about the ordinary posts that make up most of the corpus. `--set fresh` runs a
model on 200 random posts outside the eval sample, with a fixed seed. Nobody labeled
them, but precision needs only the rows a model gave: a separate Claude session,
told nothing about which model wrote which row, judges each row right, wrong or
unsure against this guide. Recall can't be checked this way.

## Who a claim is about

Every claim gets one tag, after extraction, for whose wants or behavior it
describes. "Women only date tall guys" and "my ex left me for a taller guy" are
both claims on height, but only the first is about women.

| Tag | Use it when the claim describes | Example |
|---|---|---|
| `women` | women, or some kind of women | "Women only swipe on tall guys" |
| `men` | men, or some kind of men | "Most guys don't care what you earn" |
| `people` | everyone, women and men alike, or a group not set apart by gender | "Nobody wants to date someone broke" |
| `one_person` | one particular person: an ex, a friend, someone in the video | "She said she'd never date a broke guy" |
| `unclear` | someone the quote, post and video title don't settle | "They stay for the lifestyle" |

- **Tag whoever does the wanting or choosing, not whoever is wanted.** "Women
  only date tall guys" is women. "Short men get rejected by women" is women too.
- **Some, most, or a type still counts as the group.** "Some women", "girls these
  days", "a woman who likes you" and "women in their 30s" are all women. So is
  the speaker's experience with several of them: "I'm bald and women still ask
  me out".
- **One person is someone in particular.** "She" for the woman in the video is one
  person; "she" for any woman is women.
- **Both sides wanting something is people.** When a claim says one thing about
  women and another about men, tag the half its topic comes from, or people if it
  comes from both.
- **Use the post and the video title to tell who "they" are,** but don't guess. If
  two readings are equally likely, it's unclear.

### How these labels are saved

One JSON object per line in `about_labels.jsonl`: `claim_key`, a hash of the post
id, topic and quote, and `about`. No post text. The labels start as drafts from
Claude Opus 5.6 at xhigh effort, corrected by hand with `scripts/label_about_server.py`.
The score, from `scripts/tag_about.py --set labels`, is the share of claims given
the right tag.
