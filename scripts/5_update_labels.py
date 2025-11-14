"""
5_update_labels.py
------------------
Adds track labels to the open AIFF in Audacity and saves the project as
`{album}.work.aup3`.

Usage:
    ./scripts/5_update_labels.py "Artist Name" "Album Name"
"""

import os
import sys
import time

TMPDIR = os.path.expanduser("~/tmp/Audacity")
TO_PIPE = f"/tmp/audacity_script_pipe.to.{os.getuid()}"
FROM_PIPE = f"/tmp/audacity_script_pipe.from.{os.getuid()}"

# Keep pipes open for the session
pipe_to = None
pipe_from = None

def open_pipes():
    """Open pipes to Audacity."""
    global pipe_to, pipe_from

    if not os.path.exists(TO_PIPE) or not os.path.exists(FROM_PIPE):
        print("❌ Audacity scripting pipes not found. Is Audacity running with mod-script-pipe enabled?")
        sys.exit(1)

    try:
        print(f"Opening pipe to Audacity: {TO_PIPE}")
        pipe_to = os.open(TO_PIPE, os.O_WRONLY | os.O_NONBLOCK)
        print(f"Opening pipe from Audacity: {FROM_PIPE}")
        pipe_from = os.open(FROM_PIPE, os.O_RDONLY | os.O_NONBLOCK)
        print("✅ Pipes opened successfully")
    except Exception as e:
        print(f"❌ Error opening pipes: {e}")
        sys.exit(1)

def send_command(command, timeout_seconds=30):
    """Send a command to Audacity via mod-script-pipe."""
    global pipe_to, pipe_from

    try:
        # Write command
        os.write(pipe_to, (command + '\n').encode('utf-8'))

        # Read response until we get the completion marker
        response = b""
        start_time = time.time()

        while (time.time() - start_time) < timeout_seconds:
            try:
                chunk = os.read(pipe_from, 4096)
                if chunk:
                    response += chunk
                    # Check if we got the completion marker
                    if b"BatchCommand finished:" in response:
                        break
                else:
                    # No data available, wait a bit
                    time.sleep(0.1)
            except BlockingIOError:
                # No data available yet
                time.sleep(0.1)
                continue
            except Exception as e:
                print(f"⚠️  Read error: {e}")
                break

        response_str = response.decode('utf-8', errors='ignore')
        print(f"→ {command}")

        if response_str.strip():
            # Print condensed response
            lines = [l.strip() for l in response_str.split('\n') if l.strip()]
            if lines:
                print(f"  ← {lines[-1]}")  # Just show the last line

        # Check for timeout
        if (time.time() - start_time) >= timeout_seconds:
            print(f"⚠️  Command timed out after {timeout_seconds}s")

        return response_str
    except Exception as e:
        print(f"❌ Error sending command: {e}")
        return ""

def close_pipes():
    """Close the pipes."""
    global pipe_to, pipe_from
    if pipe_to:
        os.close(pipe_to)
    if pipe_from:
        os.close(pipe_from)

def main():
    if len(sys.argv) != 3:
        print("Usage: 5_update_labels.py <artist> <album>")
        sys.exit(1)

    artist, album = sys.argv[1], sys.argv[2]
    artist_dir = os.path.join(TMPDIR, "recordings", artist)
    LABELS_PIPE = os.path.join(artist_dir, f"{album}.labels.pipe")
    AIFF_PATH = os.path.join(artist_dir, f"{album}.temp.aiff")

    if not os.path.exists(AIFF_PATH):
        print(f"❌ AIFF file not found: {AIFF_PATH}")
        sys.exit(1)

    if not os.path.exists(LABELS_PIPE):
        print(f"❌ Labels file not found: {LABELS_PIPE}")
        sys.exit(1)

    print(f"✅ Processing {album}...")

    try:
        open_pipes()

        # Close any open projects first to start fresh
        print("🔄 Closing any open projects...")
        send_command("Close:")
        time.sleep(0.5)

        # Import the AIFF file
        print(f"📂 Importing AIFF: {AIFF_PATH}")
        # Try different import commands (varies by Audacity version)
        response = send_command(f'Import2: Filename="{AIFF_PATH}"', timeout_seconds=60)

        # Check if import failed - try alternative command
        if "error" in response.lower() or "fail" in response.lower() or not response.strip():
            print("⚠️  Import2 failed, trying Import...")
            response = send_command(f'Import: Filename="{AIFF_PATH}"', timeout_seconds=60)

        time.sleep(3)  # Give it time to import

        # Verify we have audio tracks
        print("🔍 Verifying audio tracks...")
        response = send_command("GetInfo: Type=Tracks")
        if "wave" not in response.lower():
            print("⚠️  Warning: No audio tracks found after import")
            print("Response:", response)
        else:
            print("✅ Audio tracks confirmed")

        # Create the label track
        print("🏷️  Creating label track...")
        send_command("NewLabelTrack")
        time.sleep(0.3)

        # Apply labels from the pipe file
        print(f"📝 Applying labels from {LABELS_PIPE}...")
        with open(LABELS_PIPE, "r", encoding="utf-8") as f:
            label_count = 0
            for line in f:
                line = line.strip()
                if line:
                    send_command(line)
                    label_count += 1

        print(f"✅ Applied {label_count} labels")

        # Save the project
        project_path = os.path.join(artist_dir, f"{album}.work.aup3")
        print(f"💾 Saving project to {project_path}")
        send_command(f'SaveProject2: Filename="{project_path}"')
        time.sleep(1)

        print(f"\n✅ Success! Project saved: {project_path}")

        close_pipes()

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        close_pipes()
        sys.exit(1)

if __name__ == "__main__":
    main()