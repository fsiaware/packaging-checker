# Starter template

Copy this whole folder for each new video package, then replace the
example content with your own:

- `package.md` — the package note the checker reads. It shows every
  field the checker parses: the `FORMAT BAND:` declaration line, the
  `LANE:` and `VOICE:` lines, title, description, the 11-tag list, the
  pinned comment, and the stated word / pace / duration numbers. The
  bottom section of the file explains how each field is read.
- `description.txt` — the standalone description layout, for workflows
  that keep the description in its own file. When a `description.txt`
  is present in a package folder, the checker uses it instead of the
  note's description. Layout rules: first two lines are plain search
  words (no hashtags, no links), then the debate question, then the
  share line, then exactly 3 hashtags.
- `TRACKING.md` — a blank proof ledger. Start your own copy at the top
  level of your channel's records and add one row per published video.

Add your video file (`video.mp4`) and your designed thumbnail
(`thumb-*.jpg`, 1080×1920 for Shorts) to the copied folder, then run:

```bash
python3 ../check.py <your-package-folder>
```

To build a narrated-story package instead of a beat, change the note's
declaration line to `FORMAT BAND: story`, state the story-band numbers
(90–150s, ~225–475 words), and the same gates check against that band.
