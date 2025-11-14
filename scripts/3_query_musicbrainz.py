"""
3_query_musicbrainz.py
Usage: 3_query_musicbrainz.py "Artist Name" "Album Name" [ReleaseID]

Queries MusicBrainz for release info and saves:
- recordings/{artist}/{album}.query.json
- recordings/{artist}/{album}.tracks.json
"""

import sys, os, json
import musicbrainzngs

WORKDIR = os.path.expanduser("~/tmp/Audacity")
ARTIST, ALBUM = sys.argv[1], sys.argv[2]
RELEASE_ID = sys.argv[3] if len(sys.argv) > 3 else None
REC_DIR = os.path.join(WORKDIR, "recordings", ARTIST)
os.makedirs(REC_DIR, exist_ok=True)

QUERY_PATH = os.path.join(REC_DIR, f"{ALBUM}.query.json")
TRACKS_PATH = os.path.join(REC_DIR, f"{ALBUM}.tracks.json")

# --- early exit if output exists ---
if os.path.exists(TRACKS_PATH):
    print(f"SKIP: {TRACKS_PATH} already exists")
    sys.exit(0)

musicbrainzngs.set_useragent("AudacitySplit", "1.0", "sjt@example.com")

if RELEASE_ID:
    print(f"Fetching release by ID {RELEASE_ID} ...")
    release = musicbrainzngs.get_release_by_id(RELEASE_ID, includes=["recordings"])["release"]
else:
    print(f"Searching MusicBrainz for artist='{ARTIST}', album='{ALBUM}' ...")
    result = musicbrainzngs.search_releases(artist=ARTIST, release=ALBUM, limit=5)
    if not result["release-list"]:
        sys.exit("ERROR: no releases found")
    # pick the first candidate
    release = result["release-list"][0]
    RELEASE_ID = release["id"]
    # fetch full release
    release = musicbrainzngs.get_release_by_id(RELEASE_ID, includes=["recordings"])["release"]

# --- cache raw JSON ---
with open(QUERY_PATH, "w", encoding="utf-8") as f:
    json.dump(release, f, indent=2, ensure_ascii=False)
print(f"Saved MusicBrainz JSON to {QUERY_PATH}")

# --- extract tracks ---
tracks = []
for medium in release.get("medium-list", []):
    for track in medium.get("track-list", []):
        title = track["recording"]["title"]
        length_ms = int(track["length"]) if "length" in track else 0
        length_sec = length_ms / 1000.0
        tracks.append({"title": title, "length": length_sec})

if not tracks:
    sys.exit("ERROR: no tracks extracted from MusicBrainz data")

with open(TRACKS_PATH, "w", encoding="utf-8") as f:
    json.dump({"tracks": tracks}, f, indent=2, ensure_ascii=False)
print(f"Extracted {len(tracks)} tracks, wrote to {TRACKS_PATH}")
