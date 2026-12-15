# Packaging Checker

A pre-publish packaging gate for YouTube videos. Point it at a finished
video package — the video file, its upload spec, and its thumbnail — and
it returns a **SHIP / FIX** verdict against a fixed set of proven format
rules. If any hard gate fails, the verdict is FIX and the report names the
gate, the evidence, and the rule. Run it as the last step before upload,
the same way you'd run tests before shipping code.

Local, deterministic, dependency-free: Python 3 and nothing to install.
It never phones home and never guesses — anything that needs eyes on the
video is reported **MANUAL**, not scored.

## Why

Most packaging mistakes are boring and mechanical: the video drifted long,
the tag count is wrong, a hashtag crept into the title, the thumbnail is
the wrong size, the description forgot its share line. They are also the
mistakes you only notice after publishing. This checker catches them
before upload, every time, in about a second — so human judgment can go
to the parts that actually need it (the hook, the frame, the payoff).

## The two format bands

Shorts come in two shapes, and the checker enforces both:

| Band | Duration | Script budget | What it is |
|---|---|---|---|
| **beat** | 20–28s target, 30s hard cap | 55–80 spoken words | The classic short beat: one moment, one payoff |
| **story** | 90–150s (target 1:43–2:29) | ~225–475 spoken words | A narrated story with room to build |

A package **declares** its band — a `FORMAT BAND: story` line in the
package note, `"format": "story"` in a spec JSON, or `--format story` on
the command line. Undeclared means beat. The duration and word-budget
gates check against the declared band, and a runtime in neither band
(31–89s — the dead zone between them) fails: cut it down to a beat or
build it out to a story.

## What it checks

Hard gates (each report line cites its rule):

- Duration against the declared band (see above)
- Video dimensions — 1080×1920 full-bleed 9:16 for Shorts; landscape for long-form
- Exactly 11 Studio tags
- Exactly 3 hashtags in the description
- No hashtags in the title (a series number like `#73` is not a hashtag)
- Plain search words in the description's first two lines (a labelled proxy check: prose, no hashtags or links)
- Designed thumbnail present at 1080×1920 (Shorts) / 1280×720 (long-form)
- Debate beat — a two-sided question in the pinned comment or description
- Specific share beat — a send/share line that names a recipient or states a reason (a bare "share it" fails)
- Script word budget for the declared band (over-stuffing fails — it forces tempo squash)
- Narration pace ≤ ~190 wpm (if it's faster, the fix is fewer words, never a faster voice)
- Production voice noted in the package

Plus a weighted rubric (Frame-One Power, Open Loop, Mute-First Clarity,
Payoff/Receipt Strength, Freshness/Tailwind, Debate, Share, Series Pull —
two weight columns for two Shorts lanes). Only the mechanically checkable
criteria are scored; the rest are reported MANUAL with the coverage
percentage printed, so you always know how much of the score is real.

Media facts come from `ffprobe` when available (duration, dimensions)
and a pure-Python JPEG/PNG header parse (thumbnail dimensions). If a
package note states its duration/word count, the checker uses those when
no video file is present.

## How to run it

A **package** is a folder containing:

- a package note (`package.md`, `<folder-name>.md`, or any top-level `.md`)
  with the title, description, tag list, pinned comment, and stated
  numbers — see `template/` for the layout the checker reads
- optionally a separate `description.txt` (it wins over the note)
- the video file (`.mp4`/`.mov`/`.mkv`/`.webm`)
- the thumbnail, named `thumb*.jpg` or `thumb*.png`

```bash
# Check a package folder
python3 check.py path/to/package-folder

# Force a channel type: lane-a-short | lane-b-short | long-form
python3 check.py <folder> --type lane-b-short

# Check a spec directly (JSON: title, description, tags, duration_s,
# script_words, stated_wpm, voice, pinned_comment, thumbnail_path, type,
# format)
python3 check.py --spec spec.json

# Override the declared format band (beat | story)
python3 check.py <folder> --format story

# Console only, don't write report files
python3 check.py <folder> --no-write
```

Reports land in `results/<slug>.md` and `results/<slug>.json` next to
the script. Exit code: **0 = SHIP, 1 = FIX** — so it drops straight into
a build script or a pre-upload checklist.

Start from `template/`: copy the folder, fill in the example note with
your own package, and run the checker on it.

## Prove it on your own channel: the tracking ledger

A gate is only worth having if the videos that pass it actually perform.
So the workflow includes a ledger (`template/TRACKING.md`): every
published video gets one row — the date, the title, the URL, the checker
verdict at ship time — and its view counts are filled in at **24 hours,
7 days, and 30 days** after publish, read from Studio or the watch page
at that moment (never estimated, never back-filled). When a video pops,
the proof already exists: its saved checker report next to its real
numbers. When one flops, the ledger is where you find out which rule
didn't matter.

## What it is not

This checker enforces **structure**. It does not make videos viral, and
it does not pretend to: frame-one strength, mute-first clarity, payoff
and freshness are creative judgments, reported MANUAL here on purpose.
A SHIP verdict means "this package breaks none of the format rules" —
the idea still has to be worth watching.

## License

MIT — see `LICENSE`.
