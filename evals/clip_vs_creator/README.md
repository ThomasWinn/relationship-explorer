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
3. Label from the video itself. **Don't open Gemini's transcript first**: labels
   copied from its splits would score it against itself.

Once a video is labeled, don't change its rows. Fix a real mistake in its own
commit that says why, so score changes over time stay explainable.

`uv run pytest tests/test_labels.py` checks the file's format, and
`uv run python scripts/score_clip_vs_creator.py` scores each model's
transcripts against it.
