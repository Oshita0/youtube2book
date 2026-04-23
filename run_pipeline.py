"""
run_pipeline.py
One-command runner for the full YouTube -> eBook pipeline.

Usage:
  python run_pipeline.py              # full run
  python run_pipeline.py --from 3     # start from step 3
  python run_pipeline.py --only 6     # run one step only
  python run_pipeline.py --verify     # verify integrity of existing outputs
  python run_pipeline.py --check-env  # check all dependencies are installed
  python run_pipeline.py --dry-run    # show what would run, without running it
"""

import argparse
import hashlib
import importlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent

STEPS = [
    {"num": 1, "name": "Fetch Playlist Metadata",   "script": "pipeline/fetch_playlist.py",    "output": "data/playlist_metadata.json"},
    {"num": 2, "name": "Fetch Transcripts",          "script": "pipeline/fetch_transcripts.py", "output": "data/transcripts/"},
    {"num": 3, "name": "Clean Transcripts",          "script": "pipeline/clean_transcripts.py", "output": "data/transcripts/"},
    {"num": 4, "name": "Generate Chapters (Gemini)", "script": "pipeline/generate_chapters.py", "output": "data/chapters/"},
    {"num": 5, "name": "Assemble Manuscript",        "script": "pipeline/assemble_book.py",     "output": "outputs/manuscript.md"},
    {"num": 6, "name": "Render PDF",                 "script": "pipeline/render_pdf.py",        "output": "outputs/book.pdf"},
]


def run_step(step: dict, dry_run: bool = False) -> bool:
    print(f"\n{'='*60}")
    print(f"  Step {step['num']}: {step['name']}")
    print(f"{'='*60}")
    if dry_run:
        print(f"  [DRY RUN] would run: python {step['script']}")
        return True
    start  = time.time()
    result = subprocess.run([sys.executable, ROOT / step["script"]], cwd=ROOT)
    elapsed = time.time() - start
    if result.returncode != 0:
        print(f"\n❌ Step {step['num']} FAILED (exit code {result.returncode})")
        return False
    print(f"\n  ✅ Step {step['num']} done in {elapsed:.1f}s")
    return True


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    if path.is_file():
        h.update(path.read_bytes())
    elif path.is_dir():
        for f in sorted(path.iterdir()):
            if f.is_file():
                h.update(f.name.encode())
                h.update(f.read_bytes())
    return h.hexdigest()[:16]


def check_env():
    print("Checking environment …\n")
    ok = True

    required = [
        ("google.genai", "pip install google-genai"),
        ("yaml",                "pip install pyyaml"),
    ]
    optional = [
        ("youtube_transcript_api", "pip install youtube-transcript-api"),
        ("weasyprint",             "pip install weasyprint"),
        ("markdown",               "pip install markdown"),
        ("nltk",                   "pip install nltk"),
    ]

    for mod, fix in required:
        try:
            importlib.import_module(mod)
            print(f"  ✅ {mod}")
        except ImportError:
            print(f"  ❌ {mod}  →  {fix}")
            ok = False

    for mod, fix in optional:
        try:
            importlib.import_module(mod)
            print(f"  ✅ {mod} (optional)")
        except ImportError:
            print(f"  ⚠️  {mod} (optional)  →  {fix}")

    if os.environ.get("GEMINI_API_KEY"):
        print("  ✅ GEMINI_API_KEY is set")
    else:
        print("  ❌ GEMINI_API_KEY not set")
        print("     Mac/Linux : export GEMINI_API_KEY=\"AIza...\"")
        print("     Windows   : set GEMINI_API_KEY=AIza...")
        ok = False

    result = subprocess.run(["yt-dlp", "--version"], capture_output=True)
    if result.returncode == 0:
        print(f"  ✅ yt-dlp {result.stdout.decode().strip()}")
    else:
        print("  ❌ yt-dlp not found  →  pip install yt-dlp")
        ok = False

    print()
    return ok


def verify_outputs():
    print("\n🔍 Verifying pipeline outputs …\n")
    lock_path = ROOT / "pipeline.lock"
    prev = json.loads(lock_path.read_text()) if lock_path.exists() else {}
    all_ok = True
    for step in STEPS:
        out = ROOT / step["output"]
        if out.exists():
            h       = file_hash(out)
            changed = " [CHANGED]" if prev.get(step["output"]) not in ("", h) else ""
            print(f"  ✅ Step {step['num']}: {step['output']} ({h}){changed}")
        else:
            print(f"  ❌ Step {step['num']}: MISSING — {step['output']}")
            all_ok = False
    print("\n✅ All outputs present." if all_ok else "\n⚠️  Some outputs are missing.")


def main():
    parser = argparse.ArgumentParser(description="YouTube Playlist → eBook (Gemini edition)")
    parser.add_argument("--from",      dest="from_step", type=int, default=1)
    parser.add_argument("--only",      type=int,  default=None)
    parser.add_argument("--verify",    action="store_true")
    parser.add_argument("--dry-run",   action="store_true")
    parser.add_argument("--check-env", action="store_true")
    args = parser.parse_args()

    print("🚀 YouTube Playlist → eBook Pipeline  (Gemini free-tier edition)\n")

    if args.check_env:
        check_env(); return
    if args.verify:
        verify_outputs(); return

    steps = STEPS
    if args.only:
        steps = [s for s in STEPS if s["num"] == args.only]
    elif args.from_step > 1:
        steps = [s for s in STEPS if s["num"] >= args.from_step]

    print(f"Running steps: {[s['num'] for s in steps]}\n")

    lock_data = {}
    t0 = time.time()
    for step in steps:
        if not run_step(step, dry_run=args.dry_run):
            print(f"\n❌ Pipeline aborted at step {step['num']}.")
            sys.exit(1)
        out = ROOT / step["output"]
        if out.exists():
            lock_data[step["output"]] = file_hash(out)

    if not args.dry_run:
        (ROOT / "pipeline.lock").write_text(json.dumps(lock_data, indent=2))

    print(f"\n{'='*60}")
    print(f"  🎉 Pipeline complete in {time.time()-t0:.1f}s")
    print(f"{'='*60}")
    print("\n  📚 Outputs:")
    print("     outputs/book.pdf       ← Final eBook")
    print("     outputs/book.html      ← Open in any browser")
    print("     outputs/manuscript.md  ← Source Markdown")


if __name__ == "__main__":
    main()