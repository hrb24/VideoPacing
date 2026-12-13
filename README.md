## Purpose

Speeds up the idle parts of a screen recording. Each moment is labelled as waiting, typing or content, and each label plays at its own speed.

Frames are sampled a few times per second and compared with the previous sample; if enough of the screen has changed, that moment counts as content, and otherwise as waiting (with brief pauses treated as content). Typing changes too few pixels to detect reliably, so typing periods are set by hand as time ranges in the settings.

## Setup / Install

Create a virtual environment and install dependencies

```
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```
Note(s): 
- This script requires Python 3.
- The package ffmpeg is downloaded automatically the first time the script runs (via `static-ffmpeg`).

## Usage

1. Open `process.py` and edit the settings at the top: input file, output file, speeds and typing ranges.
2. Run:

```
python3 process.py
```

The script prints the expected finished length before it starts rendering.


