# Packaging Checker — Proof Tracking Ledger

One row per published video, logged when it ships, with view counts
filled in at checkpoints after publish. When a video pops, this ledger
is the proof: the video was checked by this tool, here is its saved
report, here is what it did.

Rules:
- One row per published video. No row without a saved checker report
  (the `results/<slug>.md` the checker wrote at ship time).
- View counts only from Studio / the watch page at the checkpoint
  time — never estimated, never back-filled from memory.
- Checkpoints: 24h, 7d, 30d after publish. Fill late rather than never;
  note the actual read date when a checkpoint is missed.

| # | Published | Video | URL | Checker verdict | Score | Views 24h | Views 7d | Views 30d | Notes |
|---|---|---|---|---|---|---|---|---|---|
| 1 |  |  |  |  |  |  |  |  |  |

## Case-study watch
- The first row to clear 10,000 views becomes your headline case study:
  link the video, publish its checker report next to it, and quote the
  view count with the date you read it.
