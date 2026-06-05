"""
Called by the web app: python run_job.py <url_or_path> <job_id> <output_dir>
Downloads the video if it's a URL, runs the pipeline, outputs to output_dir/<job_id>_*.
"""

import sys
import os
import tempfile
import urllib.request
from pathlib import Path
from analyse import run_pipeline

def download_file(url: str, dest: str):
    print(f"Downloading {url[:80]}...")
    # Google Drive direct download needs a cookie bypass for large files
    opener = urllib.request.build_opener()
    opener.addheaders = [("User-Agent", "Mozilla/5.0")]
    urllib.request.install_opener(opener)
    urllib.request.urlretrieve(url, dest)
    print(f"Downloaded to {dest}")

if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python run_job.py <url_or_path> <job_id> <output_dir>")
        sys.exit(1)

    input_source = sys.argv[1]
    job_id       = sys.argv[2]
    output_dir   = sys.argv[3]

    # If it's a URL, download to a temp file
    if input_source.startswith("http"):
        suffix = ".mp4"
        tmp = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
        tmp.close()
        video_path = tmp.name
        try:
            download_file(input_source, video_path)
        except Exception as e:
            print(f"Download failed: {e}", file=sys.stderr)
            sys.exit(1)
    else:
        video_path = input_source

    try:
        stats = run_pipeline(video_path, output_dir=output_dir, job_id=job_id)
    finally:
        # Clean up downloaded temp file
        if input_source.startswith("http") and os.path.exists(video_path):
            os.unlink(video_path)
