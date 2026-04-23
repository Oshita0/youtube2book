"""
Step 4: generate_chapters.py  (google-genai SDK — FREE tier)
Uses the NEW google-genai package (replaces deprecated google-generativeai).

Install:  pip install google-genai
Free key: https://aistudio.google.com/app/apikey
Set key:  export GEMINI_API_KEY="AIza..."

Free tier limits (gemini-1.5-flash):
  15 requests/minute, 1500 requests/day — plenty for 43 chapters.

Usage:
  python pipeline/generate_chapters.py             # all 43 lectures
  python pipeline/generate_chapters.py --lecture 1 # test with one lecture first
"""

import json
import os
import re
import sys
import time
import argparse
from pathlib import Path

import yaml

ROOT            = Path(__file__).parent.parent
TRANSCRIPTS_DIR = ROOT / "data" / "transcripts"
CHAPTERS_DIR    = ROOT / "data" / "chapters"
CHAPTERS_DIR.mkdir(parents=True, exist_ok=True)
PROMPTS_DIR     = ROOT / "prompts"

# Gemini free tier: 15 RPM → 5 s delay between calls keeps us safely under
RATE_LIMIT_DELAY = 5   # seconds


def load_config() -> dict:
    with open(ROOT / "config.yaml") as f:
        return yaml.safe_load(f)


def load_prompt(filename: str) -> str:
    return (PROMPTS_DIR / filename).read_text(encoding="utf-8")


def get_client(config: dict):
    """
    Initialise the google-genai client.
    Reads GEMINI_API_KEY from the environment — never hard-code the key.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("\n❌  GEMINI_API_KEY is not set!", file=sys.stderr)
        print("    Mac/Linux → export GEMINI_API_KEY=\"AIza...\"", file=sys.stderr)
        print("    Windows   → set GEMINI_API_KEY=AIza...", file=sys.stderr)
        print("    Free key  → https://aistudio.google.com/app/apikey", file=sys.stderr)
        sys.exit(1)

    try:
        from google import genai
        from google.genai import types  # noqa: F401 — confirms package is complete
    except ImportError:
        print("\n❌  google-genai is not installed.", file=sys.stderr)
        print("    Run: pip install google-genai", file=sys.stderr)
        sys.exit(1)

    client = genai.Client(api_key=api_key)
    return client


def call_gemini(client, config: dict, system_prompt: str, user_prompt: str) -> str:
    """
    One Gemini API call using the new google-genai SDK.
    Retries up to 5 times with back-off on rate-limit (429) or server errors.
    """
    from google import genai
    from google.genai import types

    # Combine system + user prompt (genai SDK uses contents list)
    full_prompt = f"{system_prompt}\n\n---\n\n{user_prompt}"

    for attempt in range(5):
        try:
            response = client.models.generate_content(
                model=config["gemini_model"],
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    temperature=config["temperature"],
                    max_output_tokens=config["max_tokens"],
                ),
            )
            return response.text

        except Exception as e:
            err = str(e)

            if "429" in err or "quota" in err.lower() or "rate" in err.lower():
                wait = 60 * (attempt + 1)   # 60 s → 120 s → 180 s …
                print(f"   ⏳ Rate limit hit. Waiting {wait}s …", file=sys.stderr)
                time.sleep(wait)

            elif "500" in err or "503" in err or "unavailable" in err.lower():
                wait = 15 * (attempt + 1)
                print(f"   ⚠️  Server error (attempt {attempt+1}). Retrying in {wait}s …",
                      file=sys.stderr)
                time.sleep(wait)

            else:
                print(f"   ❌ Gemini error: {e}", file=sys.stderr)
                raise

    raise RuntimeError("Gemini API failed after 5 attempts. "
                       "Check quota at https://aistudio.google.com")


def chunk_transcript(text: str, chunk_size: int, overlap: int) -> list:
    """
    Split a long transcript into overlapping chunks at paragraph boundaries.
    Returns list of strings, each at most chunk_size characters.
    """
    if len(text) <= chunk_size:
        return [text]

    paragraphs = text.split("\n\n")
    chunks, current, current_len = [], [], 0

    for para in paragraphs:
        plen = len(para)
        if current_len + plen > chunk_size and current:
            chunks.append("\n\n".join(current))
            # carry forward last few paragraphs as overlap context
            overlap_paras, overlap_len = [], 0
            for p in reversed(current):
                if overlap_len + len(p) <= overlap:
                    overlap_paras.insert(0, p)
                    overlap_len += len(p)
                else:
                    break
            current, current_len = overlap_paras, overlap_len
        current.append(para)
        current_len += plen

    if current:
        chunks.append("\n\n".join(current))
    return chunks


def merge_chunk_outputs(outputs: list, title: str, lecture_number: int) -> str:
    """
    Stitch prose from multiple transcript chunks into one coherent chapter.
    Deduplicates section headers; keeps only the final Key Takeaways block.
    """
    if len(outputs) == 1:
        return outputs[0]

    all_sections, header_seen = [], set()

    for chunk_output in outputs:
        parts = re.split(r"(^### .+$)", chunk_output, flags=re.MULTILINE)
        i = 0
        while i < len(parts):
            part = parts[i].strip()
            if part.startswith("### ") and i + 1 < len(parts):
                header  = part
                content = parts[i + 1].strip()
                if "Key Takeaways" in header:
                    all_sections = [(h, c) for h, c in all_sections
                                    if "Key Takeaways" not in h]
                if header not in header_seen or "Key Takeaways" in header:
                    all_sections.append((header, content))
                    header_seen.add(header)
                i += 2
            else:
                i += 1

    header = f"## Chapter {lecture_number}: {title}\n\n"
    body   = "\n\n".join(f"{h}\n\n{c}" for h, c in all_sections if c)
    return header + body


def post_check(chapter_text: str, transcript_text: str) -> list:
    """
    Lightweight hallucination check.
    Returns list of warning strings (empty = clean).
    """
    warnings = []

    invented_nums = (set(re.findall(r"\b\d{5,}\b", chapter_text))
                     - set(re.findall(r"\b\d{5,}\b", transcript_text)))
    if invented_nums:
        warnings.append(f"Possibly invented numbers: {invented_nums}")

    invented_proper = (set(re.findall(r"\b[A-Z][a-z]+ [A-Z][a-z]+\b", chapter_text))
                       - set(re.findall(r"\b[A-Z][a-z]+ [A-Z][a-z]+\b", transcript_text))
                       - {"Key Takeaways", "Standard Def", "Overview Section"})
    if invented_proper:
        warnings.append(f"Proper nouns not in transcript: {invented_proper}")

    return warnings


def generate_chapter(video: dict, total_videos: int, prev_tail: str,
                     client, config: dict,
                     system_prompt: str, user_template: str) -> str:
    """Generate one chapter from the video's cleaned transcript."""
    video_id       = video["id"]
    lecture_number = video["index"]
    title          = video["title"]
    duration_min   = int(video["duration"] / 60) if video.get("duration") else "?"

    clean_txt = TRANSCRIPTS_DIR / f"{video_id}_clean.txt"
    if not clean_txt.exists():
        return f"## Chapter {lecture_number}: {title}\n\n*[Transcript not available]*\n"

    transcript = clean_txt.read_text(encoding="utf-8")
    if "[TRANSCRIPT UNAVAILABLE" in transcript:
        return f"## Chapter {lecture_number}: {title}\n\n*[Transcript unavailable]*\n"

    chunks = chunk_transcript(transcript, config["chunk_size"], config["overlap"])
    print(f"   → {len(chunks)} chunk(s), {len(transcript):,} chars")

    chunk_outputs = []
    for i, chunk in enumerate(chunks, start=1):
        is_final    = (i == len(chunks))
        user_prompt = user_template.format(
            lecture_number=lecture_number,
            total_lectures=total_videos,
            title=title,
            duration_min=duration_min,
            chunk_part=i,
            chunk_total=len(chunks),
            prev_context=prev_tail[:500] if prev_tail else "(first chapter)",
            transcript=chunk,
            is_final_chunk_instruction=(
                "This is the FINAL chunk. End with the 'Key Takeaways' section."
                if is_final else
                "This is NOT the final chunk. Do NOT write Key Takeaways yet."
            ),
        )

        print(f"   Chunk {i}/{len(chunks)}: calling Gemini …")
        output = call_gemini(client, config, system_prompt, user_prompt)
        chunk_outputs.append(output)

        if i < len(chunks):
            time.sleep(RATE_LIMIT_DELAY)

    chapter  = merge_chunk_outputs(chunk_outputs, title, lecture_number)
    warnings = post_check(chapter, transcript)

    if warnings:
        print("   ⚠️  Post-check warnings:", file=sys.stderr)
        for w in warnings:
            print(f"      {w}", file=sys.stderr)
        chapter += "\n\n<!-- POST-CHECK WARNINGS:\n" + "\n".join(warnings) + "\n-->\n"

    return chapter


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lecture", type=int, default=None,
                        help="Process only this lecture (1-indexed). "
                             "Always test with --lecture 1 before running all 43.")
    args = parser.parse_args()

    config        = load_config()
    system_prompt = load_prompt("chapter_system.txt")
    user_template = load_prompt("chapter_user.txt")

    metadata_path = ROOT / "data" / "playlist_metadata.json"
    if not metadata_path.exists():
        print("[ERROR] Run fetch_playlist.py first.")
        sys.exit(1)

    with open(metadata_path) as f:
        videos = json.load(f)

    if args.lecture:
        videos = [v for v in videos if v["index"] == args.lecture]
        if not videos:
            print(f"[ERROR] No lecture with index {args.lecture}")
            sys.exit(1)

    client = get_client(config)

    print(f"\n🚀 Generating {len(videos)} chapter(s) using "
          f"{config['gemini_model']} (free tier) …\n")

    prev_tail = ""
    for video in videos:
        idx   = video["index"]
        title = video["title"]
        slug  = video["slug"]

        chapter_file = CHAPTERS_DIR / f"{idx:02d}_{slug}.md"

        if chapter_file.exists():
            print(f"[{idx:02d}] SKIP (already generated): {title}")
            prev_tail = chapter_file.read_text()[-500:]
            continue

        print(f"[{idx:02d}] Generating: {title}")
        chapter = generate_chapter(video, len(videos), prev_tail,
                                   client, config, system_prompt, user_template)

        chapter_file.write_text(chapter, encoding="utf-8")
        prev_tail = chapter[-500:]

        print(f"   ✅ {len(chapter.split()):,} words → {chapter_file.name}")
        print(f"   ⏱  Waiting {RATE_LIMIT_DELAY}s …\n")
        time.sleep(RATE_LIMIT_DELAY)

    print("✅ All chapters generated.")


if __name__ == "__main__":
    main()