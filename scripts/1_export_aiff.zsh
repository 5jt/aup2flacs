#!/usr/bin/env zsh
# 1_export_aiff.zsh
# Usage: 1_export_aiff.zsh "Artist Name" "Album Name"
# Produces: $WORKDIR/recordings/$ARTIST/$ALBUM.temp.aiff

set -euo pipefail
setopt localoptions NULL_GLOB

# --- Configuration ---
WORKDIR="$HOME/tmp/Audacity"
ARTIST="$1"
ALBUM="$2"

RECORDINGS_DIR="$WORKDIR/recordings/$ARTIST"
AUP3_PATH="$RECORDINGS_DIR/$ALBUM.aup3"
OUT_AIFF="$RECORDINGS_DIR/$ALBUM.temp.aiff"

PIPE_TO="/tmp/audacity_script_pipe.to.$(id -u)"
PIPE_FROM="/tmp/audacity_script_pipe.from.$(id -u)"

# --- Safety checks ---
if [[ -f "$OUT_AIFF" ]]; then
    echo "SKIP: AIFF already exists: $OUT_AIFF"
    exit 0
fi

if [[ ! -f "$AUP3_PATH" ]]; then
    echo "ERROR: source AUP3 not found: $AUP3_PATH" >&2
    exit 1
fi

# --- Ensure Audacity & pipes are available ---
ensure_audacity_running() {
    # If pipes exist, assume OK
    if [[ -p "$PIPE_TO" && -p "$PIPE_FROM" ]]; then
        return 0
    fi

    echo "Audacity scripting pipes not found. Attempting to (re)start Audacity from shell..."
    # Try to kill any existing and start a fresh instance launched from shell (preferred on macOS)
    killall Audacity 2>/dev/null || true
    /Applications/Audacity.app/Contents/MacOS/Audacity &>/dev/null &
    sleep 2

    # Wait a few seconds for pipes to be created
    local tries=0
    while (( tries < 10 )); do
        if [[ -p "$PIPE_TO" && -p "$PIPE_FROM" ]]; then
            echo "Audacity appears to be running and pipes exist."
            return 0
        fi
        sleep 0.3
        ((tries++))
    done

    echo "ERROR: Audacity pipes not visible after starting Audacity." >&2
    echo "Make sure Audacity has the 'mod-script-pipe' module enabled (Tools → Scripting) and restart Audacity." >&2
    return 1
}

if ! ensure_audacity_running; then
    exit 1
fi

# --- Helper: send script to Audacity and read replies ---
send_to_audacity() {
    local script="$1"
    # write the script into the named pipe; ensure final newline
    printf "%s\n" "$script" > "$PIPE_TO"
    # give Audacity a short moment to process and reply
    sleep 0.4
    # show the last part of the pipe-from output so user can inspect
    echo "---- Audacity response (tail) ----"
    head -n 80 "$PIPE_FROM" || true
    echo "---- end response ----"
}

# --- Open the AUP3 file in Audacity ---
echo "Opening AUP3 file in Audacity: $AUP3_PATH"
open -a Audacity "$AUP3_PATH"

# Wait for the file to open (adjust timing as needed)
echo "Waiting for project to open..."
sleep 5

# Verify the project is loaded by checking if we can get track info
echo "Verifying project is loaded..."
send_to_audacity "GetInfo: Type=Tracks"

# --- Build the export script for Audacity (quoted paths) ---
# Use Export2 with explicit Type=AIFF NumChannels=2 Rate=44100
# Note: Export2 parsing wants the filename literally; we quote it inside the command string.
export_script=$(
cat <<EOF
SelectAll:
Normalize: RemoveDCOffset=1 NormalizePeak=0.95
Export2: Filename="$OUT_AIFF" Type=AIFF NumChannels=2 Rate=44100
EOF
)

echo "Sending Normalize+Export2 to Audacity (this may take a few seconds for large projects)..."
send_to_audacity "$export_script"

# Wait a short time for file to be written (AIFF export may take longer for big projects)
echo "Waiting for AIFF to appear..."
# Poll for up to 30 seconds (adjustable)
max_wait=30
count=0
while [[ ! -f "$OUT_AIFF" && $count -lt $max_wait ]]; do
    sleep 1
    ((count++))
done

if [[ -f "$OUT_AIFF" ]]; then
    echo "SUCCESS: exported AIFF -> $OUT_AIFF"
    ls -lh "$OUT_AIFF"
    exit 0
else
    echo "ERROR: AIFF was not written to $OUT_AIFF after ${max_wait}s." >&2
    echo "Check Audacity UI for dialogs (they block scripting) and inspect the pipe output above." >&2
    exit 1
fi