# Example package note — copy this folder, replace everything, run the checker

This note is the file the checker reads. Keep the field labels exactly as
written (`- TITLE:`, `- DESCRIPTION:`, `- STUDIO TAGS (11):`,
`- PINNED COMMENT:`); the checker parses those headings. The statements
about words, pace and duration are read from the text anywhere in the
note, so state them plainly, like the STATUS line below.

- FORMAT BAND: beat
- LANE: A
- VOICE: Your TTS Voice (name and model)
- TITLE: The Night Clerk Who Wouldn't Take the Money — Example Series #1
- FILE: video.mp4 (26.4s, 1080x1920)
- THUMBNAIL: thumb-example.jpg (1080x1920, designed — frame one is the
  clerk's hand pushing the envelope back across the counter)
- DESCRIPTION:
A night clerk finds a lost envelope of cash and refuses to keep it.
Watch what the security camera caught when the owner came back.
THE QUESTION: Keep it or hand it in — what would you do? Vote in the comments.
Send this to someone who still believes in honest people.
#Shorts #GoodDeed #CaughtOnCamera
- STUDIO TAGS (11):
honest clerk story, lost money returned, security camera good deed, night shift story, found cash returned, everyday hero moment, clerk refuses money, lost envelope story, good people caught on camera, short story video, wholesome moment
- PINNED COMMENT:
THE QUESTION: 1 — He should have kept it, nobody would know. 2 — Handing it in was the only move. Drop a 1 or a 2 — what would you do?
- SCRIPT: 68 narration words, spoken at 155 wpm, no tempo change.
- OPEN LOOP: the envelope's owner is named in the first line but does not
  appear until the final beat — the loop closes on camera at the end.
- FRAME ONE: the hand pushing the envelope back; title text on the
  thumbnail is three words maximum.

## How the fields map to the checker

- `FORMAT BAND:` — `beat` (20–28s, 55–80 words) or `story` (90–150s,
  ~225–475 words). Omit the line and the checker assumes beat. A runtime
  in neither band (31–89s) fails.
- `LANE:` — `A` or `B`; selects which rubric weight column applies.
  Omit it and the generic short (lane A weights) is used.
- `VOICE:` — the production voice used, so the package records it.
- Title — never put a hashtag in it. A series number (`#1`) is fine; the
  checker does not count it as a hashtag.
- Description — first two lines are plain search words (no hashtags, no
  links); the debate question and the share line live in the body;
  exactly 3 hashtags, at the end.
- Studio tags — exactly 11, comma-separated, on one wrapped block.
- The stated numbers — the checker reads the first "N narration words",
  the first "N wpm", and a "(Ns)" duration anywhere in the note. If the
  video file is present, ffprobe's measured duration wins.
- RAW segments — if part of the audio is real recorded audio rather than
  narration, mark those segments `RAW (…)` in your script notes; the
  checker then reports the word total as MANUAL instead of guessing,
  because raw words are not in the narration count.
