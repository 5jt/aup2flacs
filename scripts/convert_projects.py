#!/usr/bin/env python3
"""
Orchestrate the full workflow for converting recordings to FLACs.
This script processes all AUP3 files in the recordings directory.

Note: This script should be run from the Audacity working directory.
It will use the .venv Python interpreter for all Python scripts.
"""

import sys
import os

# Force use of the venv Python for subprocess calls
# This ensures child processes use the venv, not system Python
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
VENV_PYTHON = os.path.join(SCRIPT_DIR, '.venv', 'bin', 'python3')

if not os.path.exists(VENV_PYTHON):
    VENV_PYTHON = os.path.join(SCRIPT_DIR, '.venv', 'bin', 'python')

if not os.path.exists(VENV_PYTHON):
    print("Error: Virtual environment not found at .venv/bin/python")
    print("Please create it with: python3 -m venv .venv")
    print("Then install requirements: .venv/bin/pip install -r requirements.txt")
    sys.exit(1)

import subprocess
import time
from pathlib import Path

def kill_audacity():
    """Kill any running Audacity instances."""
    print("Stopping any running Audacity instances...")
    try:
        subprocess.run(['killall', 'Audacity'],
                      check=False,
                      capture_output=True)
        time.sleep(2)
        print("✓ Audacity stopped")
    except Exception as e:
        print(f"Note: {e}")

def launch_audacity():
    """Launch Audacity and wait for it to be ready."""
    print("\nLaunching Audacity...")
    try:
        subprocess.Popen(['open', '-a', 'Audacity'],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)
        # Wait for Audacity to start and create pipes
        time.sleep(5)

        # Check if pipes exist
        pipe_to = f"/tmp/audacity_script_pipe.to.{os.getuid()}"
        pipe_from = f"/tmp/audacity_script_pipe.from.{os.getuid()}"

        max_wait = 30
        waited = 0
        while waited < max_wait:
            if os.path.exists(pipe_to) and os.path.exists(pipe_from):
                print("✓ Audacity launched and pipes ready")
                return True
            time.sleep(1)
            waited += 1

        print("⚠ Warning: Audacity pipes not found after 30 seconds")
        return False
    except Exception as e:
        print(f"Error launching Audacity: {e}")
        return False

def find_aup3_files(recordings_dir):
    """
    Find all AUP3 files to process.
    Returns list of tuples: (aup3_path, artist, album)
    Prioritizes .work.aup3 over .aup3 if both exist.
    """
    recordings_path = Path(recordings_dir)
    projects = []
    processed_albums = set()

    # Walk through recordings directory
    for root, dirs, files in os.walk(recordings_path):
        root_path = Path(root)

        # Skip if not in artist/album structure
        rel_path = root_path.relative_to(recordings_path)
        parts = rel_path.parts
        if len(parts) != 1:  # Should be recordings/artist/
            continue

        artist = parts[0]

        # Find AUP3 files in this directory
        aup3_files = [f for f in files if f.endswith('.aup3')]

        # Group by album name (strip .aup3 and .work)
        albums = {}
        for aup3_file in aup3_files:
            if aup3_file.endswith('.work.aup3'):
                album = aup3_file[:-10]  # Remove .work.aup3
                albums[album] = ('work', aup3_file)
            elif aup3_file.endswith('.aup3'):
                album = aup3_file[:-5]  # Remove .aup3
                if album not in albums:
                    albums[album] = ('regular', aup3_file)

        # Add to projects list
        for album, (file_type, filename) in albums.items():
            aup3_path = root_path / filename
            is_work = (file_type == 'work')
            projects.append((aup3_path, artist, album, is_work))

    return projects

def run_full_workflow(aup3_path, artist, album, venv_python):
    """Run the complete workflow for a recording."""
    print(f"\n{'='*70}")
    print(f"Processing: {artist} - {album}")
    print(f"Source: {aup3_path}")
    print(f"{'='*70}\n")

    scripts = [
        ('1_export_aiff.zsh', 'Exporting AIFF', 'zsh'),
        ('2_detect_silence.py', 'Detecting silence', 'python'),
        ('3_query_musicbrainz.py', 'Querying MusicBrainz', 'python'),
        ('4_partition_segments.py', 'Partitioning segments', 'python'),
        ('5_update_labels.py', 'Updating labels', 'python'),
        ('6_export_flacs.py', 'Exporting FLACs', 'python')
    ]

    for script_name, description, script_type in scripts:
        print(f"\n[{description}]")
        script_path = Path('scripts') / script_name

        if not script_path.exists():
            print(f"⚠ Warning: Script not found: {script_path}")
            continue

        try:
            # Open the AUP3 file before running script 6
            if script_name == '6_export_flacs.py':
                print(f"Opening {aup3_path} in Audacity...")
                subprocess.run(['open', '-a', 'Audacity', str(aup3_path)],
                             check=True)
                time.sleep(5)  # Wait for file to open

            # Build command based on script type
            if script_type == 'python':
                # Use venv Python explicitly, don't rely on shebang
                cmd = [venv_python, str(script_path), artist, album]
                print(f"  Using Python: {venv_python}")
            else:
                # For shell scripts, run directly
                cmd = ['/usr/bin/env', 'zsh', str(script_path), artist, album]

            print(f"  Command: {' '.join(cmd)}")

            # Run the script
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True
            )

            # Show output
            if result.stdout:
                print(result.stdout)

            print(f"✓ {description} completed")

        except subprocess.CalledProcessError as e:
            print(f"✗ Error running {script_name}:")
            print(f"  Return code: {e.returncode}")
            if e.stdout:
                print(f"  stdout: {e.stdout}")
            if e.stderr:
                print(f"  stderr: {e.stderr}")
            return False
        except Exception as e:
            print(f"✗ Unexpected error: {e}")
            return False

    return True

def run_export_only(aup3_path, artist, album, venv_python):
    """Run only the export script for .work.aup3 files."""
    print(f"\n{'='*70}")
    print(f"Exporting: {artist} - {album}")
    print(f"Source: {aup3_path}")
    print(f"{'='*70}\n")

    script_path = Path('scripts') / '6_export_flacs.py'

    if not script_path.exists():
        print(f"⚠ Error: Script not found: {script_path}")
        return False

    try:
        # Open the AUP3 file
        print(f"Opening {aup3_path} in Audacity...")
        subprocess.run(['open', '-a', 'Audacity', str(aup3_path)],
                     check=True)
        time.sleep(5)  # Wait for file to open

        # Run the export script with venv Python
        result = subprocess.run(
            [venv_python, str(script_path), artist, album],
            capture_output=True,
            text=True,
            check=True
        )

        # Show output
        if result.stdout:
            print(result.stdout)

        print(f"✓ Export completed")
        return True

    except subprocess.CalledProcessError as e:
        print(f"✗ Error running export:")
        print(f"  Return code: {e.returncode}")
        if e.stdout:
            print(f"  stdout: {e.stdout}")
        if e.stderr:
            print(f"  stderr: {e.stderr}")
        return False
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        return False

def main():
    print("Audacity Export Orchestration")
    print("="*70)

    # Ensure we're in the right directory
    if not Path('recordings').exists():
        print("Error: 'recordings' directory not found")
        print("Please run this script from the Audacity working directory")
        sys.exit(1)

    if not Path('scripts').exists():
        print("Error: 'scripts' directory not found")
        sys.exit(1)

    # Check for virtual environment
    venv_python = VENV_PYTHON
    print(f"Using virtual environment: {venv_python}\n")

    # Verify numpy is available
    try:
        result = subprocess.run(
            [venv_python, '-c', 'import sys; print(sys.executable)'],
            capture_output=True,
            text=True,
            check=True
        )
        print(f"Venv Python executable: {result.stdout.strip()}")

        result = subprocess.run(
            [venv_python, '-c', 'import numpy; print(numpy.__version__)'],
            capture_output=True,
            text=True,
            check=True
        )
        print(f"Verified numpy {result.stdout.strip()} is available\n")
    except subprocess.CalledProcessError as e:
        print(f"Error: Could not verify numpy in venv")
        print(f"stderr: {e.stderr}")
        print("\nPlease run: .venv/bin/pip install -r requirements.txt")
        sys.exit(1)

    # Find all AUP3 files
    print("\nScanning for AUP3 files...")
    projects = find_aup3_files('recordings')

    if not projects:
        print("No AUP3 files found in recordings/")
        sys.exit(0)

    print(f"Found {len(projects)} project(s) to process:\n")
    for aup3_path, artist, album, is_work in projects:
        workflow = "Export only" if is_work else "Full workflow"
        print(f"  - {artist} / {album} ({workflow})")

    # Kill and restart Audacity
    kill_audacity()
    if not launch_audacity():
        print("\nError: Could not launch Audacity properly")
        sys.exit(1)

    # Process each project
    print("\n" + "="*70)
    print("Starting processing...")
    print("="*70)

    successful = 0
    failed = 0

    for aup3_path, artist, album, is_work in projects:
        if is_work:
            # Run export only for .work.aup3 files
            success = run_export_only(aup3_path, artist, album, venv_python)
        else:
            # Run full workflow for regular .aup3 files
            success = run_full_workflow(aup3_path, artist, album, venv_python)

        if success:
            successful += 1
        else:
            failed += 1

    # Close Audacity
    print("\n" + "="*70)
    print("Closing Audacity...")
    kill_audacity()

    # Summary
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    print(f"Total projects: {len(projects)}")
    print(f"Successful: {successful}")
    print(f"Failed: {failed}")
    print("="*70)

    sys.exit(0 if failed == 0 else 1)

if __name__ == "__main__":
    main()