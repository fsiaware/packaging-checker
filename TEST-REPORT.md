# Packaging Checker — Test Report

How the checker was validated before release. Methodology: run it against
real, finished video packages whose outcomes were already known from
their own build records (packages that had passed full human QA and were
cleared to publish), then against a deliberately broken copy, then
against synthetic fixtures for the declared format band. No original
package was modified at any point; negative tests ran on copies.

## Real packages — 9/9 agreement with known outcomes

Nine real packages (six short-form in two different note layouts, two
long-form, plus three more short-form from a second channel layout) were
checked. All nine were known-good: cleared to publish after full QA.
The checker returned **SHIP for all nine** — 9/9 agreement.

The first pass did *not* agree: it false-failed three good packages.
Those failures were checker bugs, and fixing them is most of what this
test was for:

1. **Share-beat false FAILs.** The gate only recognised one scripted
   form of the share line ("send this to…"). A second standing form —
   a share ask carrying a stated reason in the same sentence — failed.
   Fix: the gate accepts a send/share line that names a recipient OR
   states a reason/condition; a bare "share it" still fails.
2. **Word-budget false FAIL.** A 50-word package at a comfortable pace
   failed the 55-word floor. The budget's blocking form is the pace and
   duration gates (over-stuffing is what the budget exists to prevent);
   under-fill alone violates neither. Fix: over the top FAILs; under the
   bottom WARNs; totals that include real-audio (RAW) segments, whose
   words are not in the narration count, are MANUAL.
3. **Tag lists not found.** One layout's heading carries a suffix inside
   the parentheses (`Studio tags (11, verbatim)`); the parser only
   allowed the bare number. Fix: the heading pattern accepts a suffix.
4. **Reference score misread.** The extractor that surfaces a package's
   own recorded post-build review score grabbed a sub-score instead of
   the total. Fix: it takes the largest-denominator fraction in the
   post-build paragraph.
5. **CLI argument bug.** `--spec path` (space form) silently misread
   its argument; only `--spec=path` worked. Fix: both forms are
   accepted for `--spec`, `--type` and `--format`.

## Negative test — 7/7 planted breaks caught

A copy of a known-good package was deliberately broken seven ways. The
checker caught all seven as FAIL and returned FIX (exit 1):

| Planted break | Gate that caught it |
|---|---|
| Video padded past the 30s hard cap | Shorts duration FAIL |
| Tag list cut from 11 to 9 | Exactly 11 Studio tags FAIL |
| A 4th description hashtag added | Exactly 3 hashtags FAIL |
| A hashtag appended to the title | No hashtags in title FAIL |
| Thumbnail file deleted | Designed thumbnail present FAIL |
| Share-beat line deleted from the description | Specific share beat FAIL |
| Script word count inflated past the budget | Script words FAIL |

A synthetic valid spec in `--spec` JSON mode also smoke-tested clean:
all gates PASS, SHIP, exit 0.

## Declared format band tests

When the narrated-story band was added, the same nine real packages were
re-run: **9/9 still SHIP** — the band change is invisible to undeclared
packages (a series label line such as "Format: ON CAM (…)" in one note
is correctly *not* read as a band declaration; only story / narrated /
beat / short values count).

Synthetic fixtures with real rendered media:

| Fixture | Setup | Result |
|---|---|---|
| Story pass | Declared story band, real 120.00s 1080×1920 video, 350 words, valid thumbnail and spec | **SHIP (exit 0)** — duration PASS in-band, words PASS (350 in 225–475), pace PASS (175 wpm computed), all other gates PASS |
| Dead-zone fail | Declared story band, real 60.00s video, 190 words | **FIX (exit 1)** — exactly one FAIL: duration, with the dead-zone explanation; words WARN (under band, by design), pace PASS |

`--spec` mode smoke tests: story at 120s/350 words → SHIP; story at 60s
→ FIX (duration); undeclared at 60s → FIX (the standing 30s cap).

## Judgment calls (documented, encoded deliberately)

- **Duration:** the beat band is stated as "20–28s target, do NOT cross
  30s". Encoded as: over 30s FAIL; 28–30s or under 20s WARN. This
  matches production practice — several of the passing real packages sit
  at 28–29.5s with their own prechecks recording the ≤30s line.
- **Search-words gate** is a labelled proxy (first two lines are plain
  prose, no hashtags/links). Whether the words are the *right* search
  words is not mechanical and is not claimed.
- **Long-form duration** is MANUAL: the rules encode no long-form band.
- **Rubric coverage:** roughly 56–67% of Shorts rubric weight and ~38%
  of long-form weight is mechanically checkable. Mute-First Clarity,
  Payoff/Receipt Strength and Freshness/Tailwind are always MANUAL by
  design.

## Readiness verdict

Fit to use as the last build step before a package is called ready —
with eyes open about its shape. It is a *spec-and-file* checker: it
verifies that a package's upload spec, files and documented beats
satisfy every codified packaging rule. It does not watch the video:
frame-one strength, mute-first clarity, payoff and freshness remain
human judgment, reported MANUAL rather than guessed.
