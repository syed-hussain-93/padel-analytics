"""
Core pipeline: video in → detections → active moments → highlight reel + stats
"""

import os
import json
import subprocess
import tempfile
import time
from pathlib import Path
from dotenv import load_dotenv
import cv2
import requests

load_dotenv()

FFMPEG = os.getenv("FFMPEG_PATH", "ffmpeg")
ROBOFLOW_API_KEY = os.getenv("ROBOFLOW_API_KEY")

# Roboflow public model — pretrained person detection, no training needed
ROBOFLOW_MODEL_URL = (
    "https://detect.roboflow.com/coco/13"  # COCO person detection
)

# How often to sample frames for detection (every N seconds)
SAMPLE_INTERVAL_SECONDS = 2

# A moment is "active" if >= 2 people detected with confidence > threshold
MIN_CONFIDENCE = 0.5
MIN_PEOPLE_FOR_ACTIVE = 2

# Pad each active clip by this many seconds either side
CLIP_PADDING_SECONDS = 3

# Target highlight reel length in seconds
TARGET_HIGHLIGHT_SECONDS = 90


def get_video_duration(video_path: str) -> float:
    result = subprocess.run(
        [
            FFMPEG, "-i", video_path,
            "-f", "null", "-"
        ],
        capture_output=True, text=True
    )
    for line in result.stderr.split("\n"):
        if "Duration" in line:
            time_str = line.strip().split("Duration: ")[1].split(",")[0]
            h, m, s = time_str.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    raise ValueError("Could not determine video duration")


def detect_people_in_frame(frame_path: str) -> list[dict]:
    """Call Roboflow API on a single frame, return list of detections."""
    with open(frame_path, "rb") as f:
        response = requests.post(
            ROBOFLOW_MODEL_URL,
            params={"api_key": ROBOFLOW_API_KEY},
            files={"file": f},
            timeout=15,
        )
    response.raise_for_status()
    data = response.json()
    return [
        p for p in data.get("predictions", [])
        if p.get("class") == "person" and p.get("confidence", 0) >= MIN_CONFIDENCE
    ]


def extract_active_moments(video_path: str, duration: float) -> list[dict]:
    """
    Sample frames every SAMPLE_INTERVAL_SECONDS, detect people,
    return list of active timestamps.
    """
    print(f"  Analysing {duration:.0f}s of video (sampling every {SAMPLE_INTERVAL_SECONDS}s)...")

    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    active_moments = []

    with tempfile.TemporaryDirectory() as tmp:
        timestamp = 0.0
        while timestamp < duration:
            frame_num = int(timestamp * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
            ret, frame = cap.read()

            if not ret:
                timestamp += SAMPLE_INTERVAL_SECONDS
                continue

            frame_path = os.path.join(tmp, "frame.jpg")
            cv2.imwrite(frame_path, frame)

            try:
                detections = detect_people_in_frame(frame_path)
                people_count = len(detections)
                is_active = people_count >= MIN_PEOPLE_FOR_ACTIVE

                active_moments.append({
                    "timestamp": timestamp,
                    "people_count": people_count,
                    "is_active": is_active,
                })

                status = "✓" if is_active else "·"
                print(f"  {status} {timestamp:6.1f}s — {people_count} player(s) detected")

            except Exception as e:
                print(f"  ! {timestamp:6.1f}s — detection failed: {e}")

            timestamp += SAMPLE_INTERVAL_SECONDS
            time.sleep(0.1)  # gentle rate limiting

    cap.release()
    return active_moments


def moments_to_clips(active_moments: list[dict], duration: float) -> list[dict]:
    """
    Merge consecutive active moments into clip segments with padding.
    Returns list of {start, end} dicts.
    """
    clips = []
    in_clip = False
    clip_start = 0.0

    for i, moment in enumerate(active_moments):
        is_last = i == len(active_moments) - 1

        if moment["is_active"] and not in_clip:
            clip_start = max(0, moment["timestamp"] - CLIP_PADDING_SECONDS)
            in_clip = True

        if in_clip and (not moment["is_active"] or is_last):
            clip_end = min(duration, moment["timestamp"] + CLIP_PADDING_SECONDS)
            # Ignore clips shorter than 5 seconds
            if clip_end - clip_start >= 5:
                clips.append({"start": clip_start, "end": clip_end})
            in_clip = False

    return clips


def select_highlight_clips(clips: list[dict]) -> list[dict]:
    """
    Pick clips to fill TARGET_HIGHLIGHT_SECONDS.
    Prefer longer clips. Simple greedy selection.
    """
    sorted_clips = sorted(clips, key=lambda c: c["end"] - c["start"], reverse=True)
    selected = []
    total = 0.0

    for clip in sorted_clips:
        length = clip["end"] - clip["start"]
        if total + length <= TARGET_HIGHLIGHT_SECONDS * 1.2:  # allow 20% overage
            selected.append(clip)
            total += length
        if total >= TARGET_HIGHLIGHT_SECONDS:
            break

    # Re-sort chronologically for the reel
    return sorted(selected, key=lambda c: c["start"])


def cut_highlight_reel(video_path: str, clips: list[dict], output_path: str):
    """Use FFmpeg to cut and concatenate selected clips into a highlight reel."""
    print(f"  Cutting {len(clips)} clips with FFmpeg...")

    with tempfile.TemporaryDirectory() as tmp:
        segment_paths = []

        for i, clip in enumerate(clips):
            segment_path = os.path.join(tmp, f"segment_{i:03d}.mp4")
            duration = clip["end"] - clip["start"]

            subprocess.run([
                FFMPEG, "-y",
                "-ss", str(clip["start"]),
                "-i", video_path,
                "-t", str(duration),
                "-c:v", "libx264", "-c:a", "aac",
                "-avoid_negative_ts", "make_zero",
                segment_path
            ], check=True, capture_output=True)

            segment_paths.append(segment_path)

        # Write concat file
        concat_file = os.path.join(tmp, "concat.txt")
        with open(concat_file, "w") as f:
            for path in segment_paths:
                f.write(f"file '{path}'\n")

        # Concatenate all segments
        subprocess.run([
            FFMPEG, "-y",
            "-f", "concat", "-safe", "0",
            "-i", concat_file,
            "-c", "copy",
            output_path
        ], check=True, capture_output=True)


def calculate_stats(active_moments: list[dict], clips: list[dict], duration: float) -> dict:
    """Derive basic match stats from detections."""
    active_seconds = sum(
        SAMPLE_INTERVAL_SECONDS for m in active_moments if m["is_active"]
    )
    rally_count = len(clips)
    longest_rally = max((c["end"] - c["start"] for c in clips), default=0)
    avg_people = (
        sum(m["people_count"] for m in active_moments) / len(active_moments)
        if active_moments else 0
    )

    return {
        "match_duration_seconds": round(duration),
        "rally_count": rally_count,
        "longest_rally_seconds": round(longest_rally, 1),
        "active_play_seconds": round(active_seconds),
        "active_play_percent": round((active_seconds / duration) * 100, 1) if duration else 0,
        "avg_players_detected": round(avg_people, 1),
        "highlight_clips": len(clips),
    }


def run_pipeline(video_path: str, output_dir: str = "pipeline/output") -> dict:
    """
    Full pipeline: video → stats + highlight reel.
    Returns stats dict with output file paths.
    """
    video_path = str(Path(video_path).resolve())
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    video_name = Path(video_path).stem
    highlight_path = str(output_dir / f"{video_name}_highlights.mp4")
    stats_path = str(output_dir / f"{video_name}_stats.json")

    print(f"\n🎾 Padel Analytics Pipeline")
    print(f"   Input:  {video_path}")
    print(f"   Output: {output_dir}\n")

    # Step 1: Duration
    print("1/4  Getting video duration...")
    duration = get_video_duration(video_path)
    print(f"     Duration: {duration:.0f}s ({duration/60:.1f} min)\n")

    # Step 2: Detect active moments
    print("2/4  Detecting players in frames...")
    active_moments = extract_active_moments(video_path, duration)
    print()

    # Step 3: Build clips
    print("3/4  Identifying highlight moments...")
    all_clips = moments_to_clips(active_moments, duration)
    selected_clips = select_highlight_clips(all_clips)
    print(f"     Found {len(all_clips)} active segments → selected {len(selected_clips)} for reel\n")

    # Step 4: Cut reel
    print("4/4  Cutting highlight reel...")
    if selected_clips:
        cut_highlight_reel(video_path, selected_clips, highlight_path)
        print(f"     Saved: {highlight_path}\n")
    else:
        print("     No active moments found — try lowering MIN_PEOPLE_FOR_ACTIVE\n")
        highlight_path = None

    # Stats
    stats = calculate_stats(active_moments, selected_clips, duration)
    stats["highlight_reel_path"] = highlight_path
    stats["stats_path"] = stats_path

    with open(stats_path, "w") as f:
        json.dump(stats, f, indent=2)

    print("✅ Done!\n")
    print(json.dumps(stats, indent=2))

    return stats
