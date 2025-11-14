"""
Export labeled tracks from Audacity as FLAC files with metadata.
Usage: ./scripts/6_export_flacs.py "Artist Name" "Album Name"
"""

import sys
import os
import time
from pathlib import Path

# Keep pipe file descriptors open for the entire session
pipe_to = None
pipe_from = None

def open_pipes():
    """Open pipes to Audacity."""
    global pipe_to, pipe_from

    pipe_to_path = "/tmp/audacity_script_pipe.to.{0}".format(os.getuid())
    pipe_from_path = "/tmp/audacity_script_pipe.from.{0}".format(os.getuid())

    if not os.path.exists(pipe_to_path):
        print(f"Error: Audacity scripting pipe not found at {pipe_to_path}")
        print("Make sure Audacity is running with mod-script-pipe enabled.")
        sys.exit(1)

    try:
        # Open pipes in non-blocking mode initially, then switch to blocking
        pipe_to = os.open(pipe_to_path, os.O_WRONLY)
        pipe_from = os.open(pipe_from_path, os.O_RDONLY)
    except Exception as e:
        print(f"Error opening pipes: {e}")
        sys.exit(1)

def send_command(command):
    """Send a command to Audacity via mod-script-pipe."""
    global pipe_to, pipe_from

    try:
        # Write command
        os.write(pipe_to, (command + '\n').encode('utf-8'))

        # Read response - read until we get the completion marker
        response = b""
        while True:
            chunk = os.read(pipe_from, 4096)
            if not chunk:
                break
            response += chunk
            # Audacity ends responses with "BatchCommand finished: OK\n"
            if b"BatchCommand finished:" in response:
                break

        return response.decode('utf-8')
    except Exception as e:
        print(f"Error communicating with Audacity: {e}")
        return ""

def close_pipes():
    """Close the pipes."""
    global pipe_to, pipe_from
    if pipe_to:
        os.close(pipe_to)
    if pipe_from:
        os.close(pipe_from)

def get_labels():
    """Get all labels from the current Audacity project."""
    import json

    response = send_command("GetInfo: Type=Labels")

    print(f"Raw label response:\n{response}\n")

    labels = []

    # Extract JSON from response (before "BatchCommand finished:")
    json_text = response.split("BatchCommand finished:")[0].strip()

    try:
        # Parse the JSON response
        data = json.loads(json_text)

        # The structure is [[track_id, [[start, end, "name"], ...]], ...]
        if isinstance(data, list) and len(data) > 0:
            for track_data in data:
                if isinstance(track_data, list) and len(track_data) >= 2:
                    # track_data[0] is track ID, track_data[1] is list of labels
                    label_list = track_data[1]
                    if isinstance(label_list, list):
                        for label_info in label_list:
                            if isinstance(label_info, list) and len(label_info) >= 3:
                                labels.append({
                                    'start': float(label_info[0]),
                                    'end': float(label_info[1]),
                                    'name': str(label_info[2]).strip()
                                })
    except json.JSONDecodeError as e:
        print(f"Error parsing JSON response: {e}")
        print("Response was:", json_text)
    except Exception as e:
        print(f"Error extracting labels: {e}")

    return labels

def sanitize_filename(name):
    """Sanitize track name for use as filename."""
    # Replace problematic characters
    replacements = {
        '/': '-',
        '\\': '-',
        ':': ' -',
        '*': '',
        '?': '',
        '"': '',
        '<': '',
        '>': '',
        '|': '-'
    }

    for old, new in replacements.items():
        name = name.replace(old, new)

    # Remove leading/trailing spaces and dots
    name = name.strip('. ')

    return name

def export_track(label, output_path, artist, album, track_num):
    """Export a single track with the specified label range."""
    # Select all tracks first
    send_command("SelectAll:")

    # Select the time range for this track
    select_cmd = f"Select: Start={label['start']} End={label['end']}"
    response = send_command(select_cmd)

    # Export as FLAC
    export_cmd = f'Export2: Filename="{output_path}" NumChannels=2'
    response = send_command(export_cmd)

    return response

def main():
    if len(sys.argv) != 3:
        print("Usage: ./scripts/6_export_flacs.py \"Artist Name\" \"Album Name\"")
        sys.exit(1)

    artist = sys.argv[1]
    album = sys.argv[2]

    # Create output directory
    output_dir = Path(f"~/tmp/Audacity/music/{artist}/{album}").expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Exporting tracks for {artist} - {album}")
    print(f"Output directory: {output_dir}\n")

    # Check if we should skip export (FLACs are up-to-date)
    aup3_work_path = Path(f"~/tmp/Audacity/recordings/{artist}/{album}.work.aup3").expanduser()

    if aup3_work_path.exists():
        # Find any existing FLAC files in the output directory
        existing_flacs = list(output_dir.glob("*.flac"))

        if existing_flacs:
            # Check if the first FLAC is newer than the work AUP3
            first_flac = existing_flacs[0]
            flac_mtime = first_flac.stat().st_mtime
            aup3_mtime = aup3_work_path.stat().st_mtime

            if flac_mtime > aup3_mtime:
                print(f"✓ FLACs are up-to-date (newer than {aup3_work_path.name})")
                print(f"  First FLAC: {first_flac.name}")
                print(f"  FLAC modified: {time.ctime(flac_mtime)}")
                print(f"  AUP3 modified: {time.ctime(aup3_mtime)}")
                print(f"\nSkipping export. Delete FLACs to force re-export.")
                sys.exit(0)

    # Open pipes
    print("Connecting to Audacity...")
    open_pipes()

    # Test connection
    print("Testing connection...")
    test_response = send_command("GetInfo: Type=Tracks")
    print(f"Connection test response:\n{test_response}\n")

    # Get labels from Audacity
    print("Fetching labels from Audacity...")
    labels = get_labels()

    if not labels:
        print("\nError: No labels found in the project.")
        print("Please ensure your project has labels marking each track.")
        print("\nTo add labels in Audacity:")
        print("  1. Select a time range for a track")
        print("  2. Press Ctrl+B (or Cmd+B on Mac) to add a label")
        print("  3. Type the track name")
        close_pipes()
        sys.exit(1)

    print(f"Found {len(labels)} labeled tracks:\n")
    for i, label in enumerate(labels, 1):
        print(f"  {i}. {label['name']} ({label['start']:.2f}s - {label['end']:.2f}s)")

    # Export each labeled section
    print(f"\nStarting export...\n")

    for i, label in enumerate(labels, 1):
        track_name = sanitize_filename(label['name'])
        output_path = output_dir / f"{track_name}.flac"

        print(f"[{i}/{len(labels)}] Exporting: {label['name']}")
        print(f"  File: {track_name}.flac")
        print(f"  Time: {label['start']:.2f}s - {label['end']:.2f}s")

        response = export_track(label, str(output_path), artist, album, i)

        if response and ("error" in response.lower() or "fail" in response.lower()):
            print(f"  ⚠ Warning: {response.strip()}")
        else:
            print(f"  ✓ Exported")

        # Add metadata using metaflac if available
        if os.path.exists(output_path):
            try:
                import subprocess
                result = subprocess.run([
                    'metaflac',
                    '--remove-all-tags',
                    f'--set-tag=ARTIST={artist}',
                    f'--set-tag=ALBUM={album}',
                    f'--set-tag=TITLE={label["name"]}',
                    f'--set-tag=TRACKNUMBER={i}',
                    str(output_path)
                ], check=False, capture_output=True)
                if result.returncode == 0:
                    print(f"  ✓ Metadata added")
                else:
                    print(f"  ⚠ Metadata error: {result.stderr.decode()}")
            except FileNotFoundError:
                print(f"  ⚠ metaflac not found - metadata not embedded")
                print(f"    Install with: brew install flac")

        print()

    # Close the project
    print("\nClosing Audacity project...")
    send_command("Close:")

    # Close pipes
    close_pipes()

    print(f"\n✓ Export complete! {len(labels)} tracks exported to:")
    print(f"  {output_dir}")

if __name__ == "__main__":
    main()