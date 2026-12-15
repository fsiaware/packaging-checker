#!/usr/bin/env python3
"""
Packaging Checker — local, deterministic, dependency-free.

Scores a finished video package against a fixed set of pre-publish
packaging rules (your channel's operating rules): format bands, tag and
hashtag counts, thumbnail dimensions, debate and share beats, script word
budgets and narration pace. Only rules that can be checked mechanically
are encoded. Anything that needs eyes on the video is reported MANUAL —
never guessed.

Usage:
  python3 check.py <package-folder> [--type lane-a-short|lane-b-short|long-form]
  python3 check.py --spec spec.json
  python3 check.py <folder> --no-write        (console only)
  python3 check.py <folder> --format story    (override the declared band)

Format bands: a Shorts package declares its band in the note
("FORMAT BAND: story"), in the spec JSON ("format"), or via --format.
beat/short = the 20-28s rules (the default when undeclared); story = the
NARRATED STORY band, 90-150s with a ~225-475 word budget. The duration
and word-budget gates check against the DECLARED band; a duration in
neither band (the 31-89s dead zone) fails.

Output: console report + results/<slug>.md and results/<slug>.json
(next to this script, under results/).
Verdict: SHIP if no hard gate FAILs, otherwise FIX.
"""

import json
import math
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS_DIR = os.path.join(HERE, "results")

HASHTAG_RE = re.compile(r"#[A-Za-z][A-Za-z0-9_]*")  # "#73" (series no.) is not a hashtag

# ---------------------------------------------------------------- media probes

def jpeg_size(path):
    """Return (width, height) of a JPEG by scanning for a SOF marker."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    if len(data) < 4 or data[0:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
                      0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return (w, h)
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        if i + 4 > len(data):
            break
        seglen = struct.unpack(">H", data[i + 2:i + 4])[0]
        if seglen < 2:
            break
        i += 2 + seglen
    return None


def png_size(path):
    try:
        with open(path, "rb") as f:
            head = f.read(24)
    except OSError:
        return None
    if head[:8] == b"\x89PNG\r\n\x1a\n" and len(head) >= 24:
        w, h = struct.unpack(">II", head[16:24])
        return (w, h)
    return None


def image_size(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg"):
        return jpeg_size(path)
    if ext == ".png":
        return png_size(path)
    return None


def ffprobe(path):
    """Return dict(duration_s, width, height) or None if ffprobe unavailable/fails."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height:format=duration",
             "-of", "json", path],
            capture_output=True, text=True, timeout=60)
        info = json.loads(out.stdout)
        stream = (info.get("streams") or [{}])[0]
        dur = info.get("format", {}).get("duration")
        return {"duration_s": float(dur) if dur else None,
                "width": stream.get("width"), "height": stream.get("height")}
    except Exception:
        return None

# ---------------------------------------------------------------- note parsing

def _section(text, heading_patterns, stop_patterns):
    """Extract a block of text following the first matching heading line."""
    lines = text.splitlines()
    for idx, line in enumerate(lines):
        if any(re.search(p, line) for p in heading_patterns):
            # inline content after ':' on the same line (upload-spec style)
            m = re.search(r":\s+(\S.*)$", line)
            body = []
            if m and not re.search(r"\(\d+\)\s*:?\s*$", line):
                body.append(m.group(1))
            for nxt in lines[idx + 1:]:
                if any(re.search(p, nxt) for p in stop_patterns):
                    break
                body.append(nxt)
            return "\n".join(body).strip()
    return None


STOP_HEADING = [r"^#{1,3}\s", r"^-\s+(FILE|TITLE|THUMBNAIL|DESCRIPTION|STUDIO TAGS|PINNED|LAUNCH|Category)"]


def parse_note(text):
    spec = {}
    # --- title
    m = re.search(r"(?m)^-\s*TITLE:\s*(.+)$", text)
    if not m:
        m = re.search(r"(?m)^##\s*Title.*\n\s*\n?(.+)$", text)
    if m:
        spec["title"] = m.group(1).strip()
    # --- description (upload-spec style, then ## Description section)
    desc = _section(text, [r"^-\s*DESCRIPTION:"], STOP_HEADING)
    if not desc:
        desc = _section(text, [r"^##\s*Description\s*$"],
                        [r"^#{1,3}\s", r"^##\s"])
    if desc:
        spec["description"] = desc
    # --- tags
    tags_block = _section(text, [r"^-\s*STUDIO TAGS \(\d+\):",
                                 r"^##\s*Studio tags \(\d+[^)]*\)"],
                          [r"^#{1,3}\s", r"^-\s+(PINNED|LAUNCH|Category)"])
    if tags_block:
        joined = " ".join(l.strip() for l in tags_block.splitlines() if l.strip())
        spec["tags"] = [t.strip() for t in joined.split(",") if t.strip()]
    # --- pinned / launch comment blocks
    pinned = _section(text, [r"PINNED COMMENT", r"^##\s*Pinned debate question",
                             r"^##\s*Pinned comment"], STOP_HEADING)
    if pinned:
        spec["pinned_comment"] = pinned
    # --- stated numbers
    wm = re.search(r"(\d+)\s+(?:narration\s+|spoken\s+)?words", text)
    if wm:
        spec["script_words"] = int(wm.group(1))
    pm = re.search(r"([\d.]+)\s*wpm", text)
    if pm:
        spec["stated_wpm"] = float(pm.group(1))
    dm = re.search(r"\((\d+(?:\.\d+)?)s[,\s)]", text)
    if dm:
        spec["stated_duration_s"] = float(dm.group(1))
    # --- declared format band: a line like "FORMAT BAND: story" /
    #     "Format: narrated story" / "FORMAT: beat". Values other than
    #     story/narrated/beat/short (e.g. a series label such as
    #     "Format: ON CAM (...)") are NOT band declarations and are ignored.
    fm = re.search(r"(?im)^\s*(?:-\s*)?\**FORMAT(?:\s+BAND)?\**\s*:\s*"
                   r"(story|narrated(?:\s+story)?|beat|short)\b", text)
    if fm:
        spec["format"] = "beat" if fm.group(1).lower() in ("beat", "short") \
            else "story"
    spec["has_raw_segments"] = bool(re.search(r"\bRAW\s*\(", text))
    # --- production voice, noted as a "VOICE: <name>" line in the note
    vm = re.search(r"(?im)^\s*(?:-\s*)?(?:production\s+)?voice\s*:\s*(.+)$",
                   text)
    if vm:
        spec["voice"] = vm.group(1).strip()
    # --- the package's own recorded post-build review result, if any
    #     (reference only — this checker never computes it)
    spec["external_review"] = None
    gm2 = re.search(r"(?i)POST-BUILD REVIEW:\s*PASS\s*([\d.]+)/(\d+)", text)
    if gm2:
        spec["external_review"] = f"PASS {gm2.group(1)}/{gm2.group(2)}"
    else:
        # Find the post-build bullet/paragraph and take its total score:
        # the fraction with the largest denominator (sub-scores are /10).
        pm = re.search(r"(?is)post-build.*?(?=\n- |\n## |\Z)", text)
        if pm and re.search(r"\bPASS\b", pm.group(0)):
            fracs = re.findall(r"([\d.]+)\s*/\s*(\d+)", pm.group(0))
            if fracs:
                num, den = max(fracs, key=lambda f: int(f[1]))
                spec["external_review"] = f"PASS {num}/{den}"
            else:
                spec["external_review"] = "PASS"
        elif re.search(r"(?i)post-build review[^\n]*\bPASS\b", text):
            spec["external_review"] = "PASS"
    spec["note_text"] = text
    return spec


def load_package(folder):
    spec = {"folder": folder, "slug": os.path.basename(os.path.abspath(folder))}
    note = None
    for cand in ("package.md", spec["slug"] + ".md"):
        p = os.path.join(folder, cand)
        if os.path.isfile(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                note = f.read()
            spec["note_file"] = cand
            break
    if note is None:  # any other .md at top level
        for fn in sorted(os.listdir(folder)):
            if fn.endswith(".md"):
                with open(os.path.join(folder, fn), encoding="utf-8",
                          errors="replace") as f:
                    note = f.read()
                spec["note_file"] = fn
                break
    if note:
        spec.update(parse_note(note))
    # a separate description.txt wins when present
    dtxt = os.path.join(folder, "description.txt")
    if os.path.isfile(dtxt):
        with open(dtxt, encoding="utf-8", errors="replace") as f:
            spec["description"] = f.read().strip()
    # video
    vids = [f for f in sorted(os.listdir(folder))
            if f.lower().endswith((".mp4", ".mov", ".mkv", ".webm"))]
    if vids:
        vpath = os.path.join(folder, vids[0])
        spec["video_file"] = vids[0]
        probe = ffprobe(vpath)
        if probe:
            spec["duration_s"] = probe["duration_s"]
            spec["video_width"] = probe["width"]
            spec["video_height"] = probe["height"]
    if spec.get("duration_s") is None and spec.get("stated_duration_s"):
        spec["duration_s"] = spec["stated_duration_s"]
        spec["duration_source"] = "package note (ffprobe unavailable)"
    # thumbnail
    thumbs = [f for f in sorted(os.listdir(folder))
              if f.lower().startswith("thumb") and
              f.lower().endswith((".jpg", ".jpeg", ".png"))]
    if thumbs:
        tpath = os.path.join(folder, thumbs[0])
        spec["thumbnail_file"] = thumbs[0]
        size = image_size(tpath)
        if size:
            spec["thumbnail_width"], spec["thumbnail_height"] = size
    # channel type: long-form by folder/layout or landscape video; the
    # Shorts lane (which rubric weight column applies) can be declared in
    # the note with a "LANE: A" / "LANE: B" line; default is the generic
    # "short" (lane A weights).
    hay = spec.get("note_text") or ""
    if "/longform/" in folder.replace(os.sep, "/") or spec.get("video_width") and \
            spec.get("video_height") and spec["video_width"] > spec["video_height"]:
        spec["type"] = "long-form"
    elif re.search(r"(?im)^\s*(?:-\s*)?lane\s*:\s*b\b", hay):
        spec["type"] = "lane-b-short"
    elif re.search(r"(?im)^\s*(?:-\s*)?lane\s*:\s*a\b", hay):
        spec["type"] = "lane-a-short"
    else:
        spec["type"] = "short"
    return spec

# ---------------------------------------------------------------- checks

PASS, FAIL, WARN, MANUAL = "PASS", "FAIL", "WARN", "MANUAL"


def gate(gid, name, status, detail, rule):
    return {"id": gid, "name": name, "status": status,
            "detail": detail, "rule": rule}


def run_checks(spec):
    gates = []
    is_short = spec["type"] in ("lane-a-short", "lane-b-short", "short")
    is_long = spec["type"] == "long-form"
    fmt = (spec.get("format") or "beat").lower()
    is_story = is_short and fmt == "story"
    title = spec.get("title") or ""
    desc = spec.get("description") or ""
    desc_lines = [l for l in desc.splitlines() if l.strip()]

    # ---- duration (beat band: hard target 20-28s, do NOT cross 30s.
    #      Practice treats <=30s as the pass line, 28-30s as out-of-band.)
    dur = spec.get("duration_s")
    if is_long:
        gates.append(gate("duration", "Duration (long-form)", MANUAL,
                          f"{dur:.2f}s measured; the rules this checker "
                          "encodes state no long-form duration band "
                          "(per-video rulings in a package note are not "
                          "standing rules)" if dur else
                          "duration unknown",
                          "Rules: no codified long-form duration band"))
    elif dur is None:
        gates.append(gate("duration", "Shorts duration", MANUAL,
                          "no video file and no stated duration found",
                          "Format bands: declared story band 90-150s"
                          if is_story else
                          "Format bands: beat 20-28s, never over 30s"))
    elif is_story:
        # Declared NARRATED STORY band: 90-150s passes; anything else
        # fails — including the 31-89s dead zone between the bands.
        if 90 <= dur <= 150:
            gates.append(gate("duration", "Duration (declared story band)",
                              PASS,
                              f"{dur:.2f}s inside the declared 90-150s "
                              "narrated-story band (target 1:43-2:29)",
                              "Format bands: NARRATED STORY 90-150s"))
        else:
            zone = (" — 31-89s is the dead zone between the beat and story "
                    "bands: cut to the beat band or build out to the story "
                    "band" if 30 < dur < 90 else "")
            gates.append(gate("duration", "Duration (declared story band)",
                              FAIL,
                              f"{dur:.2f}s is outside the declared story band "
                              f"(90-150s){zone}",
                              "Format bands: NARRATED STORY 90-150s"))
    elif dur > 30:
        gates.append(gate("duration", "Shorts duration", FAIL,
                          f"{dur:.2f}s exceeds the 30s hard cap",
                          "Beat band rule: do NOT cross 30s"))
    elif dur < 20 or dur > 28:
        gates.append(gate("duration", "Shorts duration", WARN,
                          f"{dur:.2f}s is outside the 20-28s target band but under "
                          "the 30s hard cap",
                          "Beat band: 20-28s target; 30s hard cap"))
    else:
        gates.append(gate("duration", "Shorts duration", PASS,
                          f"{dur:.2f}s inside 20-28s",
                          "Beat band: 20-28s target"))

    # ---- video orientation (mechanical, from ffprobe)
    vw, vh = spec.get("video_width"), spec.get("video_height")
    if vw and vh:
        want = (1080, 1920) if is_short else None
        if is_short and (vw, vh) != want:
            gates.append(gate("video_dims", "Video dimensions", FAIL,
                              f"{vw}x{vh}, expected 1080x1920 full-bleed 9:16",
                              "Rules: full-bleed 9:16 for Shorts"))
        elif is_long and vw < vh:
            gates.append(gate("video_dims", "Video dimensions", FAIL,
                              f"{vw}x{vh} is portrait; long-form is landscape",
                              "Rules: long-form is landscape"))
        else:
            gates.append(gate("video_dims", "Video dimensions", PASS,
                              f"{vw}x{vh}", "Rules: video dimensions"))
    elif spec.get("video_file"):
        gates.append(gate("video_dims", "Video dimensions", MANUAL,
                          "video present but ffprobe gave no dimensions",
                          "Rules: video dimensions"))

    # ---- exactly 11 tags
    tags = spec.get("tags")
    if tags is None:
        gates.append(gate("tags", "Exactly 11 Studio tags", MANUAL,
                          "no tag list found in the package spec",
                          "Rules: exactly 11 Studio tags"))
    elif len(tags) == 11:
        gates.append(gate("tags", "Exactly 11 Studio tags", PASS,
                          "11 tags", "Rules: exactly 11 Studio tags"))
    else:
        gates.append(gate("tags", "Exactly 11 Studio tags", FAIL,
                          f"{len(tags)} tags found, expected 11",
                          "Rules: exactly 11 Studio tags"))

    # ---- exactly 3 hashtags in description
    if not desc:
        gates.append(gate("hashtags", "Exactly 3 description hashtags", MANUAL,
                          "no description found",
                          "Rules: exactly 3 description hashtags"))
    else:
        tags_found = HASHTAG_RE.findall(desc)
        if len(tags_found) == 3:
            gates.append(gate("hashtags", "Exactly 3 description hashtags", PASS,
                              "3 hashtags: " + " ".join(tags_found),
                              "Rules: exactly 3 description hashtags"))
        else:
            gates.append(gate("hashtags", "Exactly 3 description hashtags", FAIL,
                              f"{len(tags_found)} hashtags found "
                              f"({' '.join(tags_found) or 'none'}), expected 3",
                              "Rules: exactly 3 description hashtags"))

    # ---- no hashtags in title
    if not title:
        gates.append(gate("title_hashtags", "No hashtags in title", MANUAL,
                          "no title found", "Rules: never hashtags in titles"))
    elif HASHTAG_RE.search(title):
        gates.append(gate("title_hashtags", "No hashtags in title", FAIL,
                          f"title contains {HASHTAG_RE.findall(title)}",
                          "Rules: NEVER hashtags in titles"))
    else:
        gates.append(gate("title_hashtags", "No hashtags in title", PASS,
                          "clean (series '#N' numbers are not hashtags)",
                          "Rules: never hashtags in titles"))

    # ---- first two description lines in plain search words
    # Mechanical proxy only: first two non-empty lines exist, are prose
    # (>=8 words combined), and carry no hashtag or URL.
    if len(desc_lines) < 2:
        gates.append(gate("search_words", "Search words in first two lines", MANUAL,
                          "description has fewer than two lines",
                          "Rules: plain search words in the first two lines"))
    else:
        first2 = " ".join(desc_lines[:2])
        words = len(first2.split())
        if HASHTAG_RE.search(first2) or "http" in first2:
            gates.append(gate("search_words", "Search words in first two lines", FAIL,
                              "first two lines contain a hashtag or link, not plain "
                              "search words",
                              "Rules: plain search words in the first two lines"))
        elif words >= 8:
            gates.append(gate("search_words", "Search words in first two lines", PASS,
                              f"proxy check: first two lines are plain prose "
                              f"({words} words, no hashtags/links)",
                              "Rules: plain search words in the first two lines"))
        else:
            gates.append(gate("search_words", "Search words in first two lines", WARN,
                              f"first two lines are very short ({words} words)",
                              "Rules: plain search words in the first two lines"))

    # ---- designed thumbnail (Shorts: 1080x1920; long-form: 1280x720)
    if not spec.get("thumbnail_file"):
        gates.append(gate("thumbnail", "Designed thumbnail present", FAIL,
                          "no thumb*.jpg/png file in the package folder",
                          "Rules: every Short gets a DESIGNED thumbnail "
                          "(1080x1920); every long-form a designed thumbnail"))
    else:
        tw, th = spec.get("thumbnail_width"), spec.get("thumbnail_height")
        if is_short:
            if (tw, th) == (1080, 1920):
                gates.append(gate("thumbnail", "Designed thumbnail present", PASS,
                                  f"{spec['thumbnail_file']} is 1080x1920",
                                  "Rules: Shorts designed thumbnail 1080x1920"))
            elif tw and th:
                gates.append(gate("thumbnail", "Designed thumbnail present", FAIL,
                                  f"{spec['thumbnail_file']} is {tw}x{th}, "
                                  "expected 1080x1920",
                                  "Rules: Shorts designed thumbnail 1080x1920"))
            else:
                gates.append(gate("thumbnail", "Designed thumbnail present", MANUAL,
                                  f"{spec['thumbnail_file']} present, dimensions "
                                  "unreadable", "Rules: designed thumbnail"))
        else:
            if (tw, th) == (1280, 720):
                gates.append(gate("thumbnail", "Designed thumbnail present", PASS,
                                  f"{spec['thumbnail_file']} is 1280x720",
                                  "Rules: long-form designed thumbnail 1280x720"))
            elif tw and th and tw > th:
                gates.append(gate("thumbnail", "Designed thumbnail present", WARN,
                                  f"{spec['thumbnail_file']} is {tw}x{th} landscape "
                                  "but not the standard 1280x720",
                                  "Rules: long-form designed thumbnail 1280x720"))
            elif tw and th:
                gates.append(gate("thumbnail", "Designed thumbnail present", FAIL,
                                  f"{spec['thumbnail_file']} is {tw}x{th} (portrait) "
                                  "for a long-form", "Rules: designed thumbnail"))
            else:
                gates.append(gate("thumbnail", "Designed thumbnail present", MANUAL,
                                  f"{spec['thumbnail_file']} present, dimensions "
                                  "unreadable", "Rules: designed thumbnail"))

    # ---- debate beat: a two-sided question in the pinned comment or the
    #      description (e.g. a "THE QUESTION:" line or a vote prompt)
    pinned = spec.get("pinned_comment") or ""
    debate_in_pinned = bool(pinned) and bool(
        re.search(r"\?", pinned) or
        re.search(r"(?i)\bvote\b|drop a 1|drop a 2|1\s*[—-]\s|2\s*[—-]\s", pinned))
    debate_in_desc = bool(
        re.search(r"(?i)THE QUESTION:|drop a 1 for|vote 1 or 2|vote in the comments",
                  desc))
    if debate_in_pinned or debate_in_desc:
        where = []
        if debate_in_pinned:
            where.append("pinned comment")
        if debate_in_desc:
            where.append("description")
        gates.append(gate("debate", "Debate beat present", PASS,
                          "two-sided question found in " + " + ".join(where),
                          "Rules: debate beat (two-sided question) required"))
    elif pinned or desc:
        gates.append(gate("debate", "Debate beat present", FAIL,
                          "no two-sided debate question found in the pinned "
                          "comment or the description",
                          "Rules: debate beat (two-sided question) required"))
    else:
        gates.append(gate("debate", "Debate beat present", MANUAL,
                          "no pinned comment or description to inspect",
                          "Rules: debate beat required"))

    # ---- share beat in description: a send/share line that names a
    #      recipient ("Send this to a teacher who...") or states a reason
    #      or condition ("...and if this should be public, share it").
    #      A bare "share it" with no recipient or reason does not match.
    share_hit = None
    for m in re.finditer(r"(?i)(send this to|send it to|share this|share it)\b",
                         desc):
        sentence = desc[max(0, desc.rfind(".", 0, m.start()) + 1):
                        desc.find(".", m.end()) if desc.find(".", m.end()) > 0
                        else len(desc)]
        if m.group(1).lower().startswith("send") or \
                re.search(r"(?i)\bif\b|\bto\b", sentence):
            share_hit = m.group(0)
            break
    if not desc:
        gates.append(gate("share", "Specific share beat in description", MANUAL,
                          "no description found",
                          "Rules: specific share beat required"))
    elif share_hit:
        gates.append(gate("share", "Specific share beat in description", PASS,
                          "scripted share line present (named recipient or "
                          "stated reason)",
                          "Rules: specific share beat required"))
    else:
        gates.append(gate("share", "Specific share beat in description", FAIL,
                          "no specific share beat (who to send it to and why) "
                          "found in the description",
                          "Rules: specific share beat required"))

    # ---- script word count (beat band: 55-80 for a 20-28s Short;
    #      story band: ~225-475)
    words = spec.get("script_words")
    if not is_short:
        gates.append(gate("words", "Script word budget", MANUAL,
                          "the 55-80 word budget is a Shorts rule; long-form "
                          "has no codified budget" if words else
                          "no word count stated",
                          "Rules: word budget (Shorts)"))
    elif is_story:
        # Declared story band budget: ~225-475 spoken words. Same shape as
        # the beat budget: over the top FAILs (over-stuffing forces tempo
        # squash or an over-length video); under the bottom WARNs (pace +
        # duration gates carry the blocking form); RAW segments make the
        # total MANUAL.
        wname = "Script words 225-475 (Story band)"
        if words is None:
            gates.append(gate("words", wname, MANUAL,
                              "no script word count found in the package",
                              "Format bands: story band carries ~225-475 "
                              "spoken words"))
        elif 225 <= words <= 475:
            gates.append(gate("words", wname, PASS,
                              f"{words} narration words",
                              "Format bands: story budget ~225-475"))
        elif words > 475:
            gates.append(gate("words", wname, FAIL,
                              f"{words} words exceeds the 475-word story "
                              "budget — the over-stuffing the budget exists "
                              "to prevent (it forces tempo squash or an "
                              "over-length video)",
                              "Format bands: story budget / voice integrity "
                              "rule"))
        elif spec.get("has_raw_segments"):
            gates.append(gate("words", wname, MANUAL,
                              f"{words} narration words, but the script "
                              "carries RAW real-audio segments whose words "
                              "are not in the narration count — total spoken "
                              "words cannot be verified mechanically",
                              "Rules: budget counts spoken words total"))
        else:
            gates.append(gate("words", wname, WARN,
                              f"{words} narration words is under the "
                              "225-475 story budget band; pace and duration "
                              "gates carry the blocking form of this rule",
                              "Format bands: story budget ~225-475"))
    elif words is None:
        gates.append(gate("words", "Script words 55-80 (Shorts)", MANUAL,
                          "no script word count found in the package",
                          "Rules: a 20-28s Short carries 55-80 spoken words"))
    elif 55 <= words <= 80:
        gates.append(gate("words", "Script words 55-80 (Shorts)", PASS,
                          f"{words} narration words",
                          "Rules: Shorts word budget 55-80"))
    elif words > 80:
        gates.append(gate("words", "Script words 55-80 (Shorts)", FAIL,
                          f"{words} words exceeds the 80-word budget — the "
                          "over-stuffing the budget exists to prevent (it forces "
                          "tempo squash or an over-length video)",
                          "Rules: word budget / voice integrity rule"))
    elif spec.get("has_raw_segments"):
        gates.append(gate("words", "Script words 55-80 (Shorts)", MANUAL,
                          f"{words} narration words, but the script carries RAW "
                          "real-audio segments whose words are not in the "
                          "narration count — total spoken words cannot be "
                          "verified mechanically",
                          "Rules: budget counts spoken words total"))
    else:
        # Under 55 with no raw segments: the budget states what a 20-28s
        # Short "carries" at native pace — its blocking form is the pace +
        # duration gates. Under-fill alone (e.g. a document-card build
        # whose runtime is carried by on-screen text) fails neither;
        # flag it, don't block on it.
        gates.append(gate("words", "Script words 55-80 (Shorts)", WARN,
                          f"{words} narration words is under the 55-80 budget "
                          "band; pace and duration gates carry the blocking "
                          "form of this rule", "Rules: Shorts word budget"))

    # ---- narration pace <= ~190 wpm
    wpm = spec.get("stated_wpm")
    computed = None
    if words and dur:
        computed = words / dur * 60.0
    pace_val = wpm if wpm is not None else computed
    if pace_val is None:
        gates.append(gate("pace", "Narration pace <= ~190 wpm", MANUAL,
                          "no wpm stated and cannot compute (missing words "
                          "or duration)", "Rules: pace check"))
    elif pace_val <= 190:
        src = "stated in package" if wpm is not None else "computed words/duration"
        gates.append(gate("pace", "Narration pace <= ~190 wpm", PASS,
                          f"{pace_val:.1f} wpm ({src})", "Rules: pace check"))
    else:
        gates.append(gate("pace", "Narration pace <= ~190 wpm", FAIL,
                          f"{pace_val:.1f} wpm exceeds ~190 — indicates tempo "
                          "squash; re-cut words, never speed the voice",
                          "Rules: pace check / voice integrity rule"))

    # ---- production voice noted in the package (a "VOICE: <name>" line;
    #      use your own TTS voice — the gate only checks that the package
    #      records which voice was used)
    voice = spec.get("voice")
    if voice:
        gates.append(gate("voice", "Production voice noted", PASS,
                          f"noted in the package: {voice}",
                          "Rules: production voice noted in the package"))
    else:
        gates.append(gate("voice", "Production voice noted", MANUAL,
                          "no voice noted in the package spec — cannot verify "
                          "from the package alone",
                          "Rules: production voice noted in the package"))

    return gates

# ---------------------------------------------------------------- rubric

RUBRIC = [  # (key, label, weight lane A, weight lane B / long-form*)
    ("frame_one", "Frame-One Power", 3, 3),
    ("open_loop", "Open Loop", 3, 2),
    ("mute_first", "Mute-First Clarity", 2, 2),
    ("payoff", "Payoff / Receipt Strength", 2, 2),
    ("freshness", "Freshness / Tailwind", 1, 3),
    ("debate", "Debate Trigger", 2, 2),
    ("share", "Share Trigger", 1, 1),
    ("series", "Series / Subscribe Pull", 1, 1),
]
# *The rubric defines weights for the two Shorts lanes only; long-form
#  packages are scored with the lane B column and flagged in the report.


def run_rubric(spec, gates):
    by_id = {g["id"]: g for g in gates}
    note = spec.get("note_text") or ""
    lane_b = spec["type"] in ("lane-b-short", "long-form")
    items = []
    for key, label, w_a, w_b in RUBRIC:
        w = w_b if lane_b else w_a
        status, detail = MANUAL, "requires watching/judging the video — not mechanical"
        if key == "frame_one":
            t = by_id.get("thumbnail")
            frame_doc = bool(re.search(r"(?i)frame[ -]one", note))
            if t and t["status"] == PASS and frame_doc:
                status, detail = PASS, ("designed thumbnail present and a frame-one "
                                        "treatment is documented in the package")
            elif t and t["status"] == PASS:
                status, detail = MANUAL, ("thumbnail present; frame-one strength "
                                          "itself needs eyes on the frame")
        elif key == "open_loop":
            if re.search(r"(?i)open[ -]loop", note):
                status, detail = PASS, ("an open loop is documented in the package "
                                        "(viral checklist / rubric section)")
        elif key == "debate":
            d = by_id.get("debate")
            if d:
                status, detail = d["status"], "same evidence as the debate-beat gate"
        elif key == "share":
            s = by_id.get("share")
            if s:
                status, detail = s["status"], "same evidence as the share-beat gate"
        elif key == "series":
            if re.search(r"(?i)#\d+|next episode|drops tomorrow|follow for the "
                         r"follow-up|short version is on|long-form .* on this channel|"
                         r"the follow-up lands", note + " " + (spec.get("description") or "")):
                status, detail = PASS, ("series numbering / next-episode promise / "
                                        "cross-format link documented")
        items.append({"key": key, "label": label, "weight": w,
                      "status": status, "detail": detail})
    scored = [i for i in items if i["status"] in (PASS, FAIL)]
    earned = sum(i["weight"] * 5 for i in scored if i["status"] == PASS)
    possible = sum(i["weight"] * 5 for i in scored)
    coverage = (sum(i["weight"] for i in scored) /
                sum(i["weight"] for i in items)) if items else 0
    return {"items": items,
            "mechanical_score": (earned / possible) if possible else None,
            "mechanical_coverage": coverage,
            "external_review": spec.get("external_review")}

# ---------------------------------------------------------------- report

def build_report(spec):
    gates = run_checks(spec)
    rubric = run_rubric(spec, gates)
    fails = [g for g in gates if g["status"] == FAIL]
    verdict = "FIX" if fails else "SHIP"
    return {"slug": spec["slug"], "type": spec["type"],
            "format": (spec.get("format") or "beat")
                      if spec["type"] != "long-form" else None,
            "title": spec.get("title"), "verdict": verdict,
            "gates": gates, "rubric": rubric,
            "inputs": {k: spec.get(k) for k in
                       ("note_file", "video_file", "thumbnail_file",
                        "duration_s", "script_words", "stated_wpm", "voice",
                        "format")}}


def render_md(rep):
    lines = [f"# Packaging check — {rep['slug']}", "",
             f"- Type: {rep['type']}",
             f"- Title: {rep['title'] or '(not found)'}"]
    if rep.get("format"):
        lines.insert(3, f"- Format band: {rep['format']} (declared)")
    lines += [f"- **VERDICT: {rep['verdict']}**", "",
              "## Hard gates", "",
              "| Gate | Result | Detail | Rule |",
              "|---|---|---|---|"]
    for g in rep["gates"]:
        lines.append(f"| {g['name']} | {g['status']} | {g['detail']} | {g['rule']} |")
    r = rep["rubric"]
    lines += ["", "## Weighted rubric (mechanical subset)", "",
              "| Criterion | Weight | Result | Note |",
              "|---|---|---|---|"]
    for i in r["items"]:
        lines.append(f"| {i['label']} | x{i['weight']} | {i['status']} | {i['detail']} |")
    if r["mechanical_score"] is not None:
        lines.append(f"\nMechanical score over checkable criteria: "
                     f"{r['mechanical_score'] * 100:.0f}% "
                     f"(coverage {r['mechanical_coverage'] * 100:.0f}% of total "
                     f"weight; the rest is MANUAL — human judgment).")
    if r["external_review"]:
        lines.append(f"Package's own recorded post-build review result: "
                     f"{r['external_review']} (reference only — not computed "
                     f"by this checker).")
    lines.append("")
    return "\n".join(lines)


def render_console(rep):
    out = [f"== {rep['slug']}  [{rep['type']}]  {rep['title'] or ''}"]
    for g in rep["gates"]:
        out.append(f"  [{g['status']:<6}] {g['name']}: {g['detail']}")
    r = rep["rubric"]
    for i in r["items"]:
        out.append(f"  [rubric x{i['weight']} {i['status']:<6}] {i['label']}: {i['detail']}")
    if r["mechanical_score"] is not None:
        out.append(f"  Mechanical rubric score: {r['mechanical_score'] * 100:.0f}% "
                   f"(coverage {r['mechanical_coverage'] * 100:.0f}%)")
    if r["external_review"]:
        out.append(f"  Recorded post-build review: {r['external_review']}")
    out.append(f"  ==> VERDICT: {rep['verdict']}")
    return "\n".join(out)


def main(argv):
    # support both "--key value" and "--key=value" forms
    args, opts = [], {}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a.startswith("--"):
            if "=" in a:
                k, v = a.split("=", 1)
                opts[k] = v
            elif a in ("--spec", "--type", "--format") and i + 1 < len(argv):
                opts[a] = argv[i + 1]
                i += 1
            else:
                opts[a] = True
        else:
            args.append(a)
        i += 1
    def _norm_format(v):
        return "story" if str(v).lower().startswith(("story", "narr")) \
            else "beat"

    if "--spec" in opts:
        with open(opts["--spec"], encoding="utf-8") as f:
            spec = json.load(f)
        spec.setdefault("slug", os.path.splitext(
            os.path.basename(opts["--spec"]))[0])
        spec.setdefault("type", "short")
        spec.setdefault("note_text", "")
        if spec.get("format"):
            spec["format"] = _norm_format(spec["format"])
        if "--format" in opts:
            spec["format"] = _norm_format(opts["--format"])
        if spec.get("thumbnail_path"):
            size = image_size(spec["thumbnail_path"])
            if size:
                spec["thumbnail_file"] = os.path.basename(spec["thumbnail_path"])
                spec["thumbnail_width"], spec["thumbnail_height"] = size
    elif args:
        spec = load_package(args[0])
        if "--type" in opts:
            spec["type"] = opts["--type"]
        if "--format" in opts:
            spec["format"] = _norm_format(opts["--format"])
    else:
        print(__doc__)
        return 2
    rep = build_report(spec)
    print(render_console(rep))
    if "--no-write" not in opts:
        os.makedirs(RESULTS_DIR, exist_ok=True)
        with open(os.path.join(RESULTS_DIR, rep["slug"] + ".md"), "w",
                  encoding="utf-8") as f:
            f.write(render_md(rep))
        with open(os.path.join(RESULTS_DIR, rep["slug"] + ".json"), "w",
                  encoding="utf-8") as f:
            json.dump(rep, f, indent=2)
    return 0 if rep["verdict"] == "SHIP" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
