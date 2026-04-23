import json
import re
import sys
import argparse
import requests
from pathlib import Path
import yaml

ROOT            = Path(__file__).parent.parent
TRANSCRIPTS_DIR = ROOT / "data" / "transcripts"
CHAPTERS_DIR    = ROOT / "data" / "chapters"
CHAPTERS_DIR.mkdir(parents=True, exist_ok=True)
PROMPTS_DIR     = ROOT / "prompts"

def load_config() -> dict:
    with open(ROOT / "config.yaml") as f:
        return yaml.safe_load(f)

def load_prompt(filename: str) -> str:
    return (PROMPTS_DIR / filename).read_text(encoding="utf-8")

def call_ollama(prompt: str, model: str = "llama3"):
    """Sends a request to the local Ollama server."""
    url = "http://localhost:11434/api/generate"
    payload = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": 0.1,
            "num_predict": 4096
        }
    }
    try:
        response = requests.post(url, json=payload)
        response.raise_for_status()
        return response.json()['response']
    except Exception as e:
        print(f"❌ Ollama Error: {e}")
        sys.exit(1)

def chunk_transcript(text: str, chunk_size: int = 8000):
    paragraphs = text.split("\n\n")
    chunks, current = [], []
    curr_len = 0
    for p in paragraphs:
        if curr_len + len(p) > chunk_size:
            chunks.append("\n\n".join(current))
            current, curr_len = [], 0
        current.append(p)
        curr_len += len(p)
    if current: chunks.append("\n\n".join(current))
    return chunks

def merge_chunk_outputs(outputs: list, title: str, lecture_number: int) -> str:
    """Stitches prose from multiple chunks, deduplicating headers."""
    if len(outputs) == 1:
        return f"## Chapter {lecture_number}: {title}\n\n" + outputs[0]

    all_sections, header_seen = [], set()

    for chunk_output in outputs:
        parts = re.split(r"(^### .+$)", chunk_output, flags=re.MULTILINE)
        i = 0
        while i < len(parts):
            part = parts[i].strip()
            if part.startswith("### ") and i + 1 < len(parts):
                header  = part
                content = parts[i + 1].strip()
                # Remove earlier Key Takeaways if we find a new one
                if "Key Takeaways" in header:
                    all_sections = [(h, c) for h, c in all_sections if "Key Takeaways" not in h]
                if header not in header_seen or "Key Takeaways" in header:
                    all_sections.append((header, content))
                    header_seen.add(header)
                i += 2
            else:
                i += 1

    header = f"## Chapter {lecture_number}: {title}\n\n"
    body   = "\n\n".join(f"{h}\n\n{c}" for h, c in all_sections if c)
    return header + body

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lecture", type=int, default=None)
    args = parser.parse_args()

    system_p = load_prompt("chapter_system.txt")
    user_t = load_prompt("chapter_user.txt")

    with open(ROOT / "data" / "playlist_metadata.json") as f:
        videos = json.load(f)

    if args.lecture:
        videos = [v for v in videos if v["index"] == args.lecture]

    print(f"🚀 Generating chapters using Ollama locally...")

    for video in videos:
        idx, v_id, title = video["index"], video["id"], video["title"]
        chapter_file = CHAPTERS_DIR / f"{idx:02d}_{v_id}.md"

        # --- UPGRADED SKIP LOGIC ---
        if chapter_file.exists():
            # If the file exists and is larger than 100 bytes, assume it's fully generated
            if chapter_file.stat().st_size > 100:
                print(f"⏩ [{idx:02d}] Skipping existing: {title}")
                continue
            else:
                # If it's 0 bytes or very small, it was likely interrupted last time
                print(f"⚠️ [{idx:02d}] Found incomplete file, regenerating: {title}")

        clean_txt = TRANSCRIPTS_DIR / f"{idx:02d}_{v_id}_clean.txt"
        if not clean_txt.exists(): continue

        transcript = clean_txt.read_text()
        chunks = chunk_transcript(transcript)
        
        chunk_outputs = []
        for i, chunk in enumerate(chunks):
            print(f"[{idx:02d}] Processing chunk {i+1}/{len(chunks)}...")
            
            # Tell the AI if it should write the Key Takeaways yet
            is_final = (i == len(chunks) - 1)
            instruction = user_t + (
                "\nThis is the FINAL chunk. End with the 'Key Takeaways' section." if is_final 
                else "\nThis is NOT the final chunk. Do NOT write Key Takeaways yet."
            )
            
            prompt = f"{system_p}\n\nTranscript Chunk:\n{chunk}\n\nInstruction: {instruction}"
            output = call_ollama(prompt)
            chunk_outputs.append(output)

        # Merge it perfectly
        final_chapter = merge_chunk_outputs(chunk_outputs, title, idx)
        
        chapter_file.write_text(final_chapter)
        print(f"✅ Generated {chapter_file.name}")

if __name__ == "__main__":
    main()