#!/usr/bin/env python3
"""
Purpose: Speed up the boring parts of a screen recording.

Every moment of the video is sorted into one of three kinds, and each kind
plays at its own speed, as a multiple of the original:

    WAITING  - Nothing is happening on screen (e.g., Claude is thinking/working)
    TYPING   - You are typing a prompt (time ranges listed below)
    CONTENT  - Everything else: answers streaming in, maps, scrolling

The finished length is whatever these speeds produce; it is printed before
rendering starts.

Run:  python3 process.py

"""

# ============================================================================
#  SETTINGS 
# ============================================================================

# Define input and output file names. Edit as needed.
# Acceptable file types: .mov, .mp4, .m4v, .mkv, .webm and .avi
INPUT_FILE  = "input.mov"
OUTPUT_FILE = "video.mp4"

WAITING_SPEED = 40   # How fast the waiting parts play
TYPING_SPEED  = 15   # How fast your typing plays
CONTENT_SPEED = 3    # How fast the real content plays

# When you typed, as (start, end) in seconds of the ORIGINAL recording.
# Typing changes too few pixels to detect reliably, so it's listed by hand.
# e.g., TYPING_RANGES = [(0, 36.2), (335.5, 357.5)]
TYPING_RANGES = []

# ============================================================================
#  Detection and Output 
# ============================================================================

SAMPLE_FPS         = 5      # Frames per second examined when looking for activity
CHANGE_THRESHOLD   = 0.3    # The % of the screen that must change to count as content
CONTEXT_PADDING_S  = 0.6    # Seconds kept at content speed either side of activity
MIN_WAIT_S         = 1.5    # Pauses shorter than this play at content speed
OUTPUT_WIDTH       = 1600   # Output width in pixels (height keeps the ratio)
OUTPUT_FPS         = 30
QUALITY_CRF        = 20     # Lower = better quality, bigger file

# ============================================================================

import json, os, shutil, subprocess, tempfile
import numpy as np

import static_ffmpeg
static_ffmpeg.add_paths()

SPEEDS = {"waiting": WAITING_SPEED, "typing": TYPING_SPEED, "content": CONTENT_SPEED}


def probe(path):
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height:format=duration", "-of", "json", path])
    info = json.loads(out)
    s = info["streams"][0]
    return float(info["format"]["duration"]), s["width"], s["height"]


def measure_activity(path, width, height):
    """Determine the % of the screen that changed between samples, one value per sample."""
    w = 320
    h = int(round(height * w / width / 2) * 2)
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", path, "-vf",
         f"fps={SAMPLE_FPS},scale={w}:{h},format=gray", "-f", "rawvideo", "-"])
    frames = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.int16)
    changed = (np.abs(np.diff(frames, axis=0)) > 12).mean(axis=(1, 2)) * 100
    return np.concatenate([[0.0], changed])


def label_segments(activity, duration):
    """Return a list of [kind, start_s, end_s] with kind in waiting/typing/content."""
    is_content = activity > CHANGE_THRESHOLD
    pad = int(CONTEXT_PADDING_S * SAMPLE_FPS)
    is_content = np.convolve(is_content, np.ones(2 * pad + 1), "same") > 0

    labels = np.where(is_content, "content", "waiting").astype(object)
    for start, end in TYPING_RANGES:
        labels[int(start * SAMPLE_FPS):int(end * SAMPLE_FPS)] = "typing"

    segments, start = [], 0
    for i in range(1, len(labels) + 1):
        if i == len(labels) or labels[i] != labels[start]:
            segments.append([labels[start], start / SAMPLE_FPS,
                             min(i / SAMPLE_FPS, duration)])
            start = i

    for seg in segments:                      
        # Brief pauses aren't "waiting"
        if seg[0] == "waiting" and seg[2] - seg[1] < MIN_WAIT_S:
            seg[0] = "content"

    merged = []
    for seg in segments:
        if merged and merged[-1][0] == seg[0]:
            merged[-1][2] = seg[2]
        else:
            merged.append(seg)
    return merged


def print_budget(segments):
    totals = {k: sum(e - s for kind, s, e in segments if kind == k) for k in SPEEDS}
    print("\n  kind      original   speed    finished")
    for k in totals:
        print(f"  {k:8s} {totals[k]:8.1f}s  {SPEEDS[k]:6.1f}x  {totals[k] / SPEEDS[k]:8.1f}s")
    print(f"  {'total':8s} {sum(totals.values()):8.1f}s          "
          f"{sum(totals[k] / SPEEDS[k] for k in totals):8.1f}s\n")


def render(segments):
    workdir = tempfile.mkdtemp(prefix="render_parts_")
    parts = []
    for n, (kind, start, end) in enumerate(segments):
        part = os.path.join(workdir, f"part{n:03d}.mp4")
        vf = (f"setpts=(PTS-STARTPTS)/{SPEEDS[kind]},fps={OUTPUT_FPS},"
              f"scale={OUTPUT_WIDTH}:-2:flags=lanczos,format=yuv420p")
        subprocess.check_call(
            ["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.3f}",
             "-t", f"{end - start:.3f}", "-i", INPUT_FILE, "-an", "-vf", vf,
             "-c:v", "libx264", "-preset", "veryfast", "-crf", str(QUALITY_CRF), part])
        parts.append(part)
        print(f"  piece {n + 1}/{len(segments)}", end="\r")

    listfile = os.path.join(workdir, "parts.txt")
    with open(listfile, "w") as f:
        f.writelines(f"file '{p}'\n" for p in parts)
    subprocess.check_call(
        ["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0",
         "-i", listfile, "-c", "copy", "-movflags", "+faststart", OUTPUT_FILE])
    shutil.rmtree(workdir)


def main():
    duration, width, height = probe(INPUT_FILE)
    print(f"Analysing {duration:.0f}s of video...")
    segments = label_segments(measure_activity(INPUT_FILE, width, height), duration)
    print_budget(segments)

    print(f"Rendering {len(segments)} pieces...")
    render(segments)
    print(f"\nDone: {OUTPUT_FILE} ({probe(OUTPUT_FILE)[0]:.1f}s)")


if __name__ == "__main__":
    main()
