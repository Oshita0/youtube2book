"""
Step 1: fetch_playlist.py
Fetches all video IDs, titles, and metadata from the YouTube playlist.
Uses yt-dlp — no YouTube API key required.
Output: data/playlist_metadata.json
"""

import json
import subprocess
import sys
from pathlib import Path
import yaml

ROOT = Path(__file__).parent.parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)

def load_config():
    with open(ROOT / "config.yaml") as f:
        return yaml.safe_load(f)

def fetch_playlist_metadata(playlist_id: str) -> list[dict]:
    """
    Uses yt-dlp to extract flat playlist info (no video download).
    Returns a list of dicts with: id, title, description, duration, upload_date, url
    """
    playlist_url = f"https://www.youtube.com/playlist?list={playlist_id}"
    print(f"Fetching playlist: {playlist_url}")

    cmd = [
        "yt-dlp",
        "--flat-playlist",           # don't download, just enumerate
        "--dump-json",               # one JSON object per video to stdout
        "--no-warnings",
        playlist_url,
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[ERROR] yt-dlp failed:\n{result.stderr}", file=sys.stderr)
        sys.exit(1)

    videos = []
    for i, line in enumerate(result.stdout.strip().splitlines(), start=1):
        try:
            entry = json.loads(line)
            videos.append({
                "index": i,
                "id": entry.get("id"),
                "title": entry.get("title", f"Lecture {i}"),
                "description": entry.get("description", ""),
                "duration": entry.get("duration"),        # seconds
                "upload_date": entry.get("upload_date"),  # YYYYMMDD
                "url": f"https://www.youtube.com/watch?v={entry.get('id')}",
                "slug": _slugify(entry.get("title", f"lecture-{i}")),
            })
        except json.JSONDecodeError as e:
            print(f"[WARN] Could not parse line {i}: {e}", file=sys.stderr)

    return videos


def _slugify(title: str) -> str:
    """Convert a video title to a filesystem-safe slug."""
    import re
    title = title.lower()
    title = re.sub(r"[^a-z0-9\s-]", "", title)
    title = re.sub(r"\s+", "-", title.strip())
    title = re.sub(r"-+", "-", title)
    return title[:60]


def main():
    config = load_config()
    playlist_id = config["playlist_id"]

    out_path = DATA / "playlist_metadata.json"

    # Skip if already fetched (idempotent)
    if out_path.exists():
        print(f"[SKIP] Playlist metadata already exists at {out_path}")
        with open(out_path) as f:
            videos = json.load(f)
        print(f"       Found {len(videos)} videos.")
        return videos

    videos = fetch_playlist_metadata(playlist_id)

    with open(out_path, "w") as f:
        json.dump(videos, f, indent=2)

    print(f"\n✅ Saved metadata for {len(videos)} videos → {out_path}")
    for v in videos:
        duration_min = int(v["duration"] / 60) if v["duration"] else "?"
        print(f"   [{v['index']:02d}] {v['title']} ({duration_min} min)")

    return videos


if __name__ == "__main__":
    main()
