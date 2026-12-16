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

In the YouTube player: `k` pauses, `j` and `l` jump 10 seconds, the arrow keys
jump 5, and `,` and `.` step one frame while paused. 1.25x speed is fine.
After each video, run `uv run pytest tests/test_labels.py -q` to catch typos.

Once a video is labeled, don't change its rows. Fix a real mistake in its own
commit that says why, so score changes over time stay explainable.

`uv run pytest tests/test_labels.py` checks the file's format, and
`uv run python scripts/score_clip_vs_creator.py` scores each model's
transcripts against it.
