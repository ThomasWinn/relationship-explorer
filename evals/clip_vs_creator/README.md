# Clip vs creator: hand labels

A frozen test set for one question: does the transcript give each stretch of a
reaction video the right speaker? `creator` is the channel's own host; `clip` is
anyone else (a person in a clip being reacted to, a street interviewee, a guest).

## How to label

1. Pick 10 kept reaction videos from `data/videos.csv` (`kind` is `reaction`),
   spread across the three channels.
2. Watch each one and add a row to `labels.csv` every time the speaker's role
   changes:

   ```csv
   video_id,start,end,role
   abc123XYZ,00:00,01:42,creator
   abc123XYZ,01:42,02:10,clip
   abc123XYZ,02:10,02:31,creator
   ```

   Times are `MM:SS` from the start of the video. Rows for one video must not
   overlap. Leave out music-only or silent stretches; only labeled time is
   scored.

   Label the first 10 minutes (`00:00` to `10:00`) of each video. Only
   labeled time is scored, so a partly labeled video is still a fair test,
   and 10 videos take about 2 to 3 hours instead of 4 to 5.

   Edit the file in a text editor such as VS Code. Excel and Numbers turn
   `01:42` into a clock time and break the file.
3. Label from the video itself. **Don't open Gemini's transcript first**: labels
   copied from its splits would score it against itself.

### When it isn't clear

- **Both talking at once:** label whoever you'd be listening to. When the
  host talks over a clip that keeps playing quietly underneath, that's the host.
- **Short interjections** under about 2 seconds ("wow", a laugh, "exactly"):
  don't start a new row. Leave them inside the row around them.
- **The interviewer inside a clip** (someone else's street interview the host
  is reacting to) is `clip`. Only the channel's own host is `creator`.
- **Sponsor reads, intros and outros** spoken by the host are `creator`.
- **Music, silence, or a title card with no speech:** no row.

### The labeling page (faster)

`label.html` plays each of the 10 videos and writes the rows for you: press
`c` when the host starts talking, `x` when anyone else does and `g` when
speech stops. The page takes the time from the player, ends each row where the
next one starts, and stops at 10:00. Marks are kept in the browser between
visits.

```bash
uv run python -m http.server 8000 --bind 127.0.0.1 --directory evals/clip_vs_creator
# open http://localhost:8000/label.html
```

YouTube won't play embedded videos from a page opened as a file, hence the
local server. When you're done, press "Copy labels.csv" and replace the
file's contents with it. Getting each switch within a second or two is
enough: 1.25x speed is fine.

After each video, run `uv run pytest tests/test_labels.py -q` to catch typos.

Once a video is labeled, don't change its rows. Fix a real mistake in its own
commit that says why, so score changes over time stay explainable.

`uv run pytest tests/test_labels.py` checks the file's format, and
`uv run python scripts/score_clip_vs_creator.py` scores each model's
transcripts against it. Per model it prints:

- **right:** the share of labeled seconds given the right role. Seconds the
  transcript leaves out, mostly pauses, count as wrong.
- **when transcribed:** the same, counting only the seconds the transcript
  covers, so it measures speaker mix-ups alone.
- **untranscribed:** the share of labeled seconds it left out.
- **split offset:** the median distance between its speaker changes and yours.

To try another model on the labeled part only, for a fraction of the cost:

```bash
uv run python scripts/transcribe_videos.py --model <model id> --labeled --first-minutes 10
uv run python scripts/score_clip_vs_creator.py
```

Results so far are in DESIGN.md, under the transcription model record.
