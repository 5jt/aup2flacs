"""
2_detect_silence.py
Usage: 2_detect_silence.py "Artist Name" "Album Name"

Reads recordings/{artist}/{album}.temp.aiff
and writes recordings/{artist}/{album}.silences.json
listing start/end times of track regions.

Requires:
    pip install ffmpeg-python pydub soundfile numpy
"""

import sys, json, os
import numpy as np
import soundfile as sf

WORKDIR = os.path.expanduser("~/tmp/Audacity")
ARTIST, ALBUM = sys.argv[1], sys.argv[2]
REC_DIR = os.path.join(WORKDIR, "recordings", ARTIST)
AIFF_PATH = os.path.join(REC_DIR, f"{ALBUM}.temp.aiff")
JSON_PATH = os.path.join(REC_DIR, f"{ALBUM}.silences.json")

# --- early exit if output exists ---
if os.path.exists(JSON_PATH):
    print(f"SKIP: {JSON_PATH} already exists")
    sys.exit(0)

# --- read audio ---
if not os.path.exists(AIFF_PATH):
    sys.exit(f"ERROR: {AIFF_PATH} not found")

print(f"Loading audio: {AIFF_PATH}")
audio, samplerate = sf.read(AIFF_PATH, always_2d=True)
mono = audio.mean(axis=1)
duration = len(mono) / samplerate
print(f"Duration: {duration:.1f}s  Sample rate: {samplerate}")

# --- parameters ---
window_ms = 200          # analysis window
silence_thresh_db = -45  # below this (dBFS) counts as silence
min_silence_dur = 1.0    # seconds

win_len = int(samplerate * window_ms / 1000)
if win_len < 1:
    sys.exit("Invalid window size")

# --- compute RMS over windows ---
n_windows = len(mono) // win_len
rms = np.sqrt(np.mean(mono[:n_windows*win_len].reshape(n_windows, win_len)**2, axis=1))
dbfs = 20 * np.log10(rms + 1e-9)
time_axis = np.arange(n_windows) * (window_ms / 1000)

# --- detect silence regions ---
is_silence = dbfs < silence_thresh_db
silence_spans = []
in_sil = False
start_t = None
for t, sil in zip(time_axis, is_silence):
    if sil and not in_sil:
        in_sil = True
        start_t = t
    elif not sil and in_sil:
        in_sil = False
        end_t = t
        if end_t - start_t >= min_silence_dur:
            silence_spans.append((start_t, end_t))
if in_sil:
    silence_spans.append((start_t, time_axis[-1]))

# --- infer track boundaries ---
if not silence_spans:
    sys.exit("WARNING: no long silences detected")

split_points = []

# Skip initial silence entirely if it starts at 0
start_offset = 0.0
if silence_spans and silence_spans[0][0] == 0.0:
    start_offset = silence_spans[0][1]  # skip this silent region

split_points.append(start_offset)

for start, end in silence_spans:
    if start == 0.0:
        continue  # we already handled initial silence
    split_points.append(end)

split_points.append(duration)

regions = [
    {"start": float(split_points[i]), "end": float(split_points[i + 1])}
    for i in range(len(split_points) - 1)
]

# --- save JSON ---
with open(JSON_PATH, "w") as f:
    json.dump(regions, f, indent=2)
print(f"Wrote {JSON_PATH} with {len(regions)} regions")
