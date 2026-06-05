"""
Core pipeline: video in → motion-based highlights → stats

Highlight detection: OpenCV motion scoring (free, no API, works offline)
Player count stat:   Roboflow person detection (sampled, not every frame)
"""

import os
import json
import subprocess
import tempfile
from pathlib import Path
from dotenv import load_dotenv
import cv2
import numpy as np
import requests

load_dotenv()

FFMPEG        = os.getenv("FFMPEG_PATH", "/opt/homebrew/bin/ffmpeg")
ROBOFLOW_API_KEY  = os.getenv("ROBOFLOW_API_KEY")
ROBOFLOW_MODEL_URL = "https://detect.roboflow.com/coco/13"

# Motion detection — tune these if needed
MOTION_SAMPLE_FPS   = 2      # frames per second to analyse (2 = every 0.5s)
MOTION_THRESHOLD    = 25     # pixel difference to count as "moved"
ACTIVE_PIXEL_RATIO  = 0.02   # >2% of pixels changed = motion detected
SMOOTHING_WINDOW    = 5      # smooth motion scores over N samples

# Clip building
MIN_CLIP_SECONDS    = 4      # ignore clips shorter than this
CLIP_PADDING_SECS   = 2      # pad each clip either side
TARGET_REEL_SECS    = 90     # aim for ~90s highlight reel

# Roboflow — only sample every 30s to keep API calls low
PLAYER_SAMPLE_INTERVAL = 30
ROBOFLOW_CONFIDENCE    = 0.5


# ─── Video utils ─────────────────────────────────────────────────────────────

def get_video_duration(video_path: str) -> float:
    result = subprocess.run(
        [FFMPEG, "-i", video_path, "-f", "null", "-"],
        capture_output=True, text=True
    )
    for line in result.stderr.split("\n"):
        if "Duration" in line:
            t = line.strip().split("Duration: ")[1].split(",")[0]
            h, m, s = t.split(":")
            return int(h) * 3600 + int(m) * 60 + float(s)
    raise ValueError("Could not determine video duration")


# ─── Motion detection ─────────────────────────────────────────────────────────

def compute_motion_scores(video_path: str, duration: float) -> list[dict]:
    """
    Sample video at MOTION_SAMPLE_FPS.
    For each frame, compute fraction of pixels that changed vs previous frame.
    Returns list of {timestamp, motion_score} dicts.
    """
    print(f"  Scanning {duration:.0f}s at {MOTION_SAMPLE_FPS} fps sample rate...")

    cap = cv2.VideoCapture(video_path)
    native_fps = cap.get(cv2.CAP_PROP_FPS)
    frame_step = max(1, int(native_fps / MOTION_SAMPLE_FPS))

    scores = []
    prev_gray = None
    frame_idx = 0

    while True:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (21, 21), 0)
        timestamp = frame_idx / native_fps

        if prev_gray is not None:
            diff = cv2.absdiff(prev_gray, gray)
            _, thresh = cv2.threshold(diff, MOTION_THRESHOLD, 255, cv2.THRESH_BINARY)
            motion_score = np.count_nonzero(thresh) / thresh.size
            scores.append({"timestamp": timestamp, "motion_score": motion_score})

        prev_gray = gray
        frame_idx += frame_step

    cap.release()
    return scores


def smooth_scores(scores: list[dict]) -> list[dict]:
    """Apply a rolling average to reduce noise."""
    values = [s["motion_score"] for s in scores]
    smoothed = []
    half = SMOOTHING_WINDOW // 2
    for i, s in enumerate(scores):
        window = values[max(0, i - half): i + half + 1]
        smoothed.append({**s, "motion_score": sum(window) / len(window)})
    return smoothed


def scores_to_clips(scores: list[dict], duration: float) -> list[dict]:
    """
    Convert motion score timeline into discrete clips.
    A clip starts when motion exceeds threshold and ends when it drops off.
    Each clip also carries its avg motion score for ranking.
    """
    clips = []
    in_clip = False
    clip_start = 0.0
    clip_scores = []

    for s in scores:
        is_active = s["motion_score"] >= ACTIVE_PIXEL_RATIO

        if is_active and not in_clip:
            clip_start = max(0.0, s["timestamp"] - CLIP_PADDING_SECS)
            clip_scores = []
            in_clip = True

        if in_clip:
            clip_scores.append(s["motion_score"])

        if in_clip and not is_active:
            clip_end = min(duration, s["timestamp"] + CLIP_PADDING_SECS)
            if clip_end - clip_start >= MIN_CLIP_SECONDS:
                clips.append({
                    "start": clip_start,
                    "end": clip_end,
                    "avg_motion": sum(clip_scores) / len(clip_scores) if clip_scores else 0,
                    "duration": clip_end - clip_start,
                })
            in_clip = False
            clip_scores = []

    # Close any open clip at end of video
    if in_clip:
        clip_end = duration
        if clip_end - clip_start >= MIN_CLIP_SECONDS:
            clips.append({
                "start": clip_start,
                "end": clip_end,
                "avg_motion": sum(clip_scores) / len(clip_scores) if clip_scores else 0,
                "duration": clip_end - clip_start,
            })

    return clips


def select_highlights(clips: list[dict]) -> list[dict]:
    """
    Pick the most action-packed clips to fill TARGET_REEL_SECS.
    Rank by avg motion score (intensity), not length.
    """
    # Score = avg_motion * sqrt(duration) — reward both intensity and length
    ranked = sorted(
        clips,
        key=lambda c: c["avg_motion"] * (c["duration"] ** 0.5),
        reverse=True
    )

    selected = []
    total = 0.0

    for clip in ranked:
        if total >= TARGET_REEL_SECS:
            break
        # Cap individual clips at 20s to ensure variety
        clip_duration = min(clip["duration"], 20.0)
        if total + clip_duration <= TARGET_REEL_SECS * 1.2:
            # If we're capping the clip, trim from the start (most exciting = peak motion)
            trimmed = {**clip, "end": clip["start"] + clip_duration, "duration": clip_duration}
            selected.append(trimmed)
            total += clip_duration

    return sorted(selected, key=lambda c: c["start"])


# ─── Roboflow player count (sampled) ─────────────────────────────────────────

def sample_player_count(video_path: str, duration: float) -> float:
    """
    Sample a handful of frames to estimate avg players on court.
    Used for stats only — not for highlight detection.
    """
    if not ROBOFLOW_API_KEY:
        return 0.0

    cap = cv2.VideoCapture(video_path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    counts = []

    with tempfile.TemporaryDirectory() as tmp:
        t = PLAYER_SAMPLE_INTERVAL
        while t < duration:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
            ret, frame = cap.read()
            if not ret:
                t += PLAYER_SAMPLE_INTERVAL
                continue

            frame_path = os.path.join(tmp, "frame.jpg")
            cv2.imwrite(frame_path, frame)

            try:
                with open(frame_path, "rb") as f:
                    resp = requests.post(
                        ROBOFLOW_MODEL_URL,
                        params={"api_key": ROBOFLOW_API_KEY},
                        files={"file": f},
                        timeout=15,
                    )
                resp.raise_for_status()
                people = [
                    p for p in resp.json().get("predictions", [])
                    if p.get("class") == "person"
                    and p.get("confidence", 0) >= ROBOFLOW_CONFIDENCE
                ]
                counts.append(len(people))
                print(f"  Player sample @ {t:.0f}s → {len(people)} detected")
            except Exception as e:
                print(f"  Player sample @ {t:.0f}s → failed ({e})")

            t += PLAYER_SAMPLE_INTERVAL

    cap.release()
    return round(sum(counts) / len(counts), 1) if counts else 0.0


# ─── FFmpeg highlight reel ────────────────────────────────────────────────────

def cut_highlight_reel(video_path: str, clips: list[dict], output_path: str):
    print(f"  Cutting {len(clips)} clips...")

    with tempfile.TemporaryDirectory() as tmp:
        segments = []

        for i, clip in enumerate(clips):
            seg = os.path.join(tmp, f"seg_{i:03d}.mp4")
            subprocess.run([
                FFMPEG, "-y",
                "-ss", str(clip["start"]),
                "-i", video_path,
                "-t", str(clip["duration"]),
                "-c:v", "libx264", "-c:a", "aac",
                "-avoid_negative_ts", "make_zero",
                seg
            ], check=True, capture_output=True)
            segments.append(seg)

        concat = os.path.join(tmp, "concat.txt")
        with open(concat, "w") as f:
            for seg in segments:
                f.write(f"file '{seg}'\n")

        subprocess.run([
            FFMPEG, "-y",
            "-f", "concat", "-safe", "0",
            "-i", concat,
            "-c", "copy",
            output_path
        ], check=True, capture_output=True)


# ─── Stats ───────────────────────────────────────────────────────────────────

def calculate_stats(
    scores: list[dict],
    clips: list[dict],
    selected: list[dict],
    duration: float,
    avg_players: float,
) -> dict:
    active_seconds = sum(
        1 / MOTION_SAMPLE_FPS
        for s in scores
        if s["motion_score"] >= ACTIVE_PIXEL_RATIO
    )
    return {
        "match_duration_seconds": round(duration),
        "match_duration_minutes": round(duration / 60, 1),
        "rally_count": len(clips),
        "longest_rally_seconds": round(max((c["duration"] for c in clips), default=0), 1),
        "active_play_seconds": round(active_seconds),
        "active_play_percent": round((active_seconds / duration) * 100, 1) if duration else 0,
        "avg_players_detected": avg_players,
        "highlight_clips_selected": len(selected),
        "highlight_reel_duration_seconds": round(sum(c["duration"] for c in selected), 1),
    }


# ─── Main pipeline ────────────────────────────────────────────────────────────

def run_pipeline(video_path: str, output_dir: str = "pipeline/output", job_id: str | None = None) -> dict:
    video_path = str(Path(video_path).resolve())
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)

    name = job_id if job_id else Path(video_path).stem
    highlight_path = str(out / f"{name}_highlights.mp4")
    stats_path     = str(out / f"{name}_stats.json")

    print(f"\n🎾 Padel Analytics Pipeline")
    print(f"   Input:  {video_path}")
    print(f"   Output: {out}\n")

    # 1. Duration
    print("1/5  Getting duration...")
    duration = get_video_duration(video_path)
    print(f"     {duration:.0f}s ({duration/60:.1f} min)\n")

    # 2. Motion scoring
    print("2/5  Computing motion scores...")
    raw_scores = compute_motion_scores(video_path, duration)
    scores = smooth_scores(raw_scores)
    print(f"     {len(scores)} samples analysed\n")

    # 3. Build clips from motion
    print("3/5  Identifying active clips...")
    all_clips = scores_to_clips(scores, duration)
    selected  = select_highlights(all_clips)
    print(f"     {len(all_clips)} clips found → {len(selected)} selected for reel\n")

    # 4. Cut reel
    print("4/5  Cutting highlight reel...")
    if selected:
        cut_highlight_reel(video_path, selected, highlight_path)
        print(f"     Saved: {highlight_path}\n")
    else:
        print("     No clips found. Try lowering ACTIVE_PIXEL_RATIO.\n")
        highlight_path = None

    # 5. Player count (Roboflow, sampled)
    print("5/5  Sampling player count via Roboflow...")
    avg_players = sample_player_count(video_path, duration)
    print()

    # Stats
    stats = calculate_stats(scores, all_clips, selected, duration, avg_players)
    stats["highlight_reel_path"] = highlight_path
    stats["stats_path"] = stats_path

    with open(stats_path, "w") as f:
        json.dump(stats, f, indent=2)

    print("✅ Done!\n")
    print(json.dumps(stats, indent=2))
    return stats
