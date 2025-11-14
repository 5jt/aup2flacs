"""
4_partition_segments.py
Usage: 4_partition_segments.py "Artist Name" "Album Name"

- Reads {album}.silences.json and {album}.tracks.json
- Computes segment -> track partition
- Writes updated tracks.json, label pipe, and save pipe
"""

import os, json
WORKDIR = os.path.expanduser("~/tmp/Audacity")

ARTIST, ALBUM = os.sys.argv[1], os.sys.argv[2]
REC_DIR = os.path.join(WORKDIR, "recordings", ARTIST)

SILENCES_JSON = os.path.join(REC_DIR, f"{ALBUM}.silences.json")
TRACKS_JSON  = os.path.join(REC_DIR, f"{ALBUM}.tracks.json")
LABELS_PIPE  = os.path.join(REC_DIR, f"{ALBUM}.labels.pipe")
SAVE_PIPE    = os.path.join(REC_DIR, f"{ALBUM}.save.pipe")
WORK_AUP3    = os.path.join(REC_DIR, f"{ALBUM}.work.aup3")

# --- read segments and tracks ---
with open(SILENCES_JSON, "r", encoding="utf-8") as f:
    silences = json.load(f)
    # compute segment durations in seconds
    segments = [item["end"] - item["start"] for item in silences]

with open(TRACKS_JSON, "r", encoding="utf-8") as f:
    tracks_data = json.load(f)["tracks"]

track_lengths = [t["length"] for t in tracks_data]


# --- APL-style partition: cumulative sum approach ---
def optimal_partition(T, S, slack=0.2):
    """Return list of track indices (1-based) for each segment in S."""
    partitions = []
    cum_T = [sum(T[:i+1]) + slack*i for i in range(len(T))]
    total = 0.0
    track_idx = 0
    for s in S:
        total += s
        while track_idx < len(cum_T) - 1 and total > cum_T[track_idx]:
            track_idx += 1
        partitions.append(track_idx + 1)  # 1-based
    return partitions

# partition = optimal_partition(track_lengths, segments)

def optimal_partition_dp(T, S, slack=0.0):
    """
    Partition ordered segments S into len(T) contiguous groups (one per track)
    to minimise sum |sum(group) - (T[i] + slack)|.

    Args:
        T : list[float]  -- target track lengths (M items)
        S : list[float]  -- segment lengths (N items), segments are atomic and ordered
        slack : float    -- optional per-track slack (seconds)

    Returns:
        partition : list[int]  -- length N, partition[i] in 1..M gives track index for segment i
        best_cost : float      -- total cost achieved (sum of absolute differences)
    Raises:
        ValueError if len(T) > len(S) (cannot assign at least one segment per track)
    """
    import math

    M = len(T)
    N = len(S)
    if M > N:
        raise ValueError("More tracks than segments: cannot assign at least one segment per track.")

    # prefix sums for S (1-based indexing convenience)
    pref = [0.0] * (N + 1)
    for i in range(1, N + 1):
        pref[i] = pref[i - 1] + S[i - 1]

    # helper: sum of segments i..j (1-based indices)
    def seg_sum(i, j):
        return pref[j] - pref[i - 1]

    # cost of assigning segments i..j to track t (0-based t)
    def cost(i, j, t):
        s = seg_sum(i, j)
        return abs(s - (T[t] + slack))

    # dp[j][m] = minimal cost to partition first j segments into first m tracks
    # Use large value for infinity
    INF = float("inf")
    dp = [[INF] * (M + 1) for _ in range(N + 1)]
    prev = [[-1] * (M + 1) for _ in range(N + 1)]
    dp[0][0] = 0.0

    # Fill DP
    for j in range(1, N + 1):
        # m cannot exceed min(j, M)
        for m in range(1, min(j, M) + 1):
            best_k = -1
            best_val = INF
            # k is number of segments assigned to first m-1 tracks -> k in [m-1, j-1]
            for k in range(m - 1, j):
                val = dp[k][m - 1] + cost(k + 1, j, m - 1)
                if val < best_val:
                    best_val = val
                    best_k = k
            dp[j][m] = best_val
            prev[j][m] = best_k

    # Reconstruct partition mapping segments 1..N to tracks 1..M
    partition = [0] * N
    j = N
    m = M
    while m > 0:
        k = prev[j][m]
        if k is None or k < 0:
            # defensive: something went wrong
            raise RuntimeError("Backtrack failure in optimal_partition_dp")
        for idx in range(k + 1, j + 1):
            partition[idx - 1] = m  # 1-based track index
        j = k
        m -= 1

    best_cost = dp[N][M]
    return partition

partition = optimal_partition_dp(track_lengths, segments)

# --- update tracks.json ---
tracks_out = {
    "segments": segments,
    "partition": partition,
    "tracks": tracks_data
}
with open(TRACKS_JSON, "w", encoding="utf-8") as f:
    json.dump(tracks_out, f, indent=2, ensure_ascii=False)
print(f"Wrote partition and tracks to {TRACKS_JSON}")

# --- generate Audacity label pipe with SetLabel commands ---
current_time = 0.0
prev_part = None
lines = []
label_idx = 0  # label counter within the track
for seg, part in zip(segments, partition):
    if part != prev_part:
        title = tracks_data[part - 1]["title"]
        safe_title = title.replace('"', "'")
        lines.append(f"SelectTime: Start={current_time:.6f} End={current_time + seg:.6f}\n")
        lines.append("AddLabel:\n")  # adds empty label at selection
        lines.append(f'SetLabel: Label={label_idx} Text="{safe_title}" Start={current_time:.6f} End={current_time + seg:.6f}\n')
        label_idx += 1
    current_time += seg
    prev_part = part

with open(LABELS_PIPE, "w", encoding="utf-8") as f:
    f.writelines(lines)
print(f"Wrote Audacity label script to {LABELS_PIPE}")

# --- generate save pipe ---
with open(SAVE_PIPE, "w", encoding="utf-8") as f:
    f.write(f"SaveProject: Filename={WORK_AUP3}\n")
print(f"Wrote Audacity save script to {SAVE_PIPE}")
