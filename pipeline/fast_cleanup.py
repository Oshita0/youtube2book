import re
from pathlib import Path

# Adjust this if your ROOT is different, but based on your previous scripts this should work
ROOT = Path(__file__).parent.parent
CHAPTERS_DIR = ROOT / "data" / "chapters"

# Dictionary of bad patterns and their correct replacements
REPLACEMENTS = {
    # 1. Aggressively nuke ANY sentence containing "final chunk"
    r"(?i).*final chunk.*\n?": "",
    
    # 2. Nuke the tensor definition anywhere it appears, regardless of spacing
    r"\[STANDARD DEF\]\s*A tensor is a multidimensional array\.?": "",
    
    # 3. Fix the specific broken math string manually
    r"\$\\$y\\_1=f\(x\\_1\)\\$\\$y\\_2=f\(y\\_1\)\\$\.\.\.\\$y\\_n=f\(y\\_\\{n-1\\}\)\\$\\$": "`y_1 = f(x_1), y_2 = f(y_1) ... y_n = f(y_{n-1})`",
    
    # Clean up any leftover math escape characters just in case
    r"\\_": "_",
    r"\\\$": "$"
}

def clean_chapters():
    if not CHAPTERS_DIR.exists():
        print(f"❌ Could not find {CHAPTERS_DIR}")
        return

    files_cleaned = 0
    for file_path in CHAPTERS_DIR.glob("*.md"):
        content = file_path.read_text(encoding="utf-8")
        original_content = content
        
        # Apply all replacements
        for pattern, replacement in REPLACEMENTS.items():
            content = re.sub(pattern, replacement, content)
            
        # If changes were made, save the file
        if content != original_content:
            file_path.write_text(content, encoding="utf-8")
            print(f"✅ Cleaned up: {file_path.name}")
            files_cleaned += 1

    print(f"\n🎉 Done! Cleaned {files_cleaned} files in milliseconds.")

if __name__ == "__main__":
    clean_chapters()