"""
Entry point: python pipeline/run.py <path_to_video>

Examples:
  python pipeline/run.py pipeline/input/my_match.mp4
  python pipeline/run.py /Users/me/Downloads/padel_game.mov
"""

import sys
from pathlib import Path
from analyse import run_pipeline

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python pipeline/run.py <path_to_video>")
        sys.exit(1)

    video = sys.argv[1]

    if not Path(video).exists():
        print(f"Error: file not found — {video}")
        sys.exit(1)

    run_pipeline(video)
