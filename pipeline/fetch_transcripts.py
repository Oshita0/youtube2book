import json
import subprocess
from pathlib import Path
import mlx_whisper

# Setup paths
ROOT = Path(__file__).parent.parent
DATA_DIR = ROOT / "data"
TRANSCRIPTS_DIR = DATA_DIR / "transcripts"
AUDIO_DIR = DATA_DIR / "audio"

def fetch_and_transcribe():
    # Ensure directories exist
    TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)

    # Load playlist metadata
    metadata_file = DATA_DIR / "playlist_metadata.json"
    if not metadata_file.exists():
        print("Error: playlist_metadata.json not found. Run fetch_playlist.py first.")
        return

    with open(metadata_file, "r") as f:
        playlist = json.load(f)

    print("Using Apple MLX optimized Whisper for max speed on M1/M2...")

    for idx, video in enumerate(playlist):
        video_id = video["id"]
        title = video["title"]
        
        transcript_path = TRANSCRIPTS_DIR / f"{idx+1:02d}_{video_id}.txt"
        audio_path = AUDIO_DIR / f"{video_id}.m4a"

        # Skip if we already have the transcript
        if transcript_path.exists():
            print(f"[{idx+1}/{len(playlist)}] Skipping {video_id} - Transcript already exists.")
            continue

        print(f"\n[{idx+1}/{len(playlist)}] Processing '{title}' ({video_id})...")

        # 1. Download Audio using yt-dlp
        if not audio_path.exists():
            print("  -> Downloading audio track...")
            cmd = [
                "yt-dlp",
                "-f", "bestaudio[ext=m4a]",
                "-o", str(audio_path),
                f"https://www.youtube.com/watch?v={video_id}"
            ]
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
        # 2. Transcribe Audio using MLX
        if audio_path.exists():
            print("  -> Transcribing audio with Apple MLX (Super Fast Mode)...")
            
            # Using the MLX-optimized base model
            result = mlx_whisper.transcribe(
                str(audio_path), 
                path_or_hf_repo="mlx-community/whisper-base-mlx"
            )
            
            with open(transcript_path, "w", encoding="utf-8") as f:
                f.write(result["text"])
            
            print("  -> Transcription saved successfully.")
            
            # Clean up audio file
            audio_path.unlink()
        else:
            print(f"  -> ERROR: Failed to download audio for {video_id}")

if __name__ == "__main__":
    fetch_and_transcribe()