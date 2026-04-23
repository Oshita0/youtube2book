"""
Step 6: render_pdf.py
Converts manuscript.md → book.html → book.pdf

PDF engine priority (tries each in order, uses first that works):
  1. WeasyPrint        — best quality, needs libpango (may fail on Mac+Anaconda)
  2. pdfkit/wkhtmltopdf — good quality, needs wkhtmltopdf installed
  3. Chromium headless — great quality, needs Chrome/Chromium installed
  4. HTML only        — always works; open book.html in Chrome → Print → Save as PDF

On Mac with Anaconda, option 4 (Chrome print) is the most reliable fallback
and produces a perfectly good PDF. Instructions are printed automatically.
"""

import re
import sys
from pathlib import Path

import yaml

ROOT        = Path(__file__).parent.parent
OUTPUTS_DIR = ROOT / "outputs"
OUTPUTS_DIR.mkdir(exist_ok=True)


def load_config() -> dict:
    with open(ROOT / "config.yaml") as f:
        return yaml.safe_load(f)


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{title}</title>
<style>
  @page {{
    size: A4;
    margin: 2.2cm 2cm 2.2cm 2.5cm;
  }}
  body {{
    font-family: Georgia, 'Times New Roman', serif;
    font-size: 11pt;
    line-height: 1.7;
    color: #1a1a1a;
    max-width: 860px;
    margin: 0 auto;
    padding: 40px 20px;
  }}
  h1 {{
    font-size: 26pt;
    text-align: center;
    margin: 60px 0 10px;
    line-height: 1.3;
  }}
  h2 {{
    font-size: 17pt;
    font-weight: bold;
    margin: 50px 0 14px;
    padding-bottom: 6px;
    border-bottom: 2px solid #333;
    page-break-after: avoid;
  }}
  h3 {{
    font-size: 13pt;
    font-weight: bold;
    margin: 28px 0 8px;
    color: #222;
    page-break-after: avoid;
  }}
  p   {{ margin: 0 0 12px 0; text-align: justify; }}
  code {{
    font-family: 'Fira Code', 'Courier New', monospace;
    font-size: 9pt;
    background: #f4f4f4;
    padding: 1px 4px;
    border-radius: 3px;
  }}
  pre {{
    background: #f4f4f4;
    border-left: 4px solid #555;
    padding: 12px 14px;
    overflow-x: auto;
    margin: 14px 0;
    page-break-inside: avoid;
  }}
  pre code {{ background: none; padding: 0; font-size: 8.5pt; line-height: 1.5; }}
  ul, ol  {{ margin: 6px 0 14px 28px; }}
  li      {{ margin-bottom: 4px; }}
  blockquote {{
    margin: 12px 20px;
    padding-left: 14px;
    border-left: 3px solid #aaa;
    color: #555;
    font-style: italic;
  }}
  table {{ border-collapse: collapse; width: 100%; margin: 14px 0; font-size: 10pt; }}
  th    {{ background: #333; color: #fff; padding: 6px 10px; text-align: left; }}
  td    {{ border: 1px solid #ccc; padding: 5px 10px; }}
  tr:nth-child(even) td {{ background: #f9f9f9; }}
  hr    {{ border: none; border-top: 1px solid #ddd; margin: 30px 0; }}
  .page-break {{ page-break-after: always; }}
  /* Print styles */
  @media print {{
    body  {{ max-width: 100%; padding: 0; }}
    h2    {{ page-break-before: auto; }}
    pre   {{ white-space: pre-wrap; }}
  }}
</style>
</head>
<body>
{body}
</body>
</html>"""


def md_to_html(md: str) -> str:
    """Convert Markdown to HTML using the markdown package."""
    try:
        import markdown
        html = markdown.markdown(
            md,
            extensions=["extra", "toc", "sane_lists"],
        )
    except ImportError:
        print("[WARN] markdown package not installed. Using basic fallback.")
        print("       Run: pip install markdown")
        # Very basic fallback
        html = md
        html = re.sub(r"^# (.+)$",   r"<h1>\1</h1>",   html, flags=re.MULTILINE)
        html = re.sub(r"^## (.+)$",  r"<h2>\1</h2>",   html, flags=re.MULTILINE)
        html = re.sub(r"^### (.+)$", r"<h3>\1</h3>",   html, flags=re.MULTILINE)
        html = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html)
        html = re.sub(r"\*(.+?)\*",     r"<em>\1</em>",         html)
        html = re.sub(r"`(.+?)`",       r"<code>\1</code>",     html)
        html = re.sub(r"\n\n", "<br><br>", html)

    # Handle \newpage markers
    html = re.sub(r"\\newpage", '<div class="page-break"></div>', html)
    # Strip HTML comments
    html = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)
    return html


def try_weasyprint(html_path: Path, pdf_path: Path) -> bool:
    """Attempt PDF generation with WeasyPrint. Returns True on success."""
    try:
        import weasyprint
        print("   Trying WeasyPrint …")
        weasyprint.HTML(filename=str(html_path)).write_pdf(str(pdf_path))
        return True
    except Exception as e:
        print(f"   WeasyPrint failed: {e}")
        return False


def try_pdfkit(html_path: Path, pdf_path: Path) -> bool:
    """Attempt PDF generation with pdfkit (needs wkhtmltopdf). Returns True on success."""
    try:
        import pdfkit
        print("   Trying pdfkit / wkhtmltopdf …")
        pdfkit.from_file(str(html_path), str(pdf_path))
        return True
    except Exception as e:
        print(f"   pdfkit failed: {e}")
        return False


def try_chromium(html_path: Path, pdf_path: Path) -> bool:
    """Attempt PDF generation with headless Chrome/Chromium. Returns True on success."""
    import subprocess, shutil
    for browser in ["google-chrome", "chromium", "chromium-browser",
                    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]:
        if shutil.which(browser) or Path(browser).exists():
            print(f"   Trying headless Chrome: {browser} …")
            result = subprocess.run([
                browser,
                "--headless", "--disable-gpu",
                f"--print-to-pdf={pdf_path}",
                "--no-margins",
                str(html_path),
            ], capture_output=True)
            if result.returncode == 0 and pdf_path.exists():
                return True
    print("   Headless Chrome not found.")
    return False


def print_manual_instructions(html_path: Path, pdf_path: Path):
    """Print clear instructions for the Chrome manual print fallback."""
    print()
    print("=" * 60)
    print("  📄 HTML generated successfully!")
    print("  ⚠️  Automatic PDF rendering not available on this system.")
    print()
    print("  To create the PDF manually (takes 30 seconds):")
    print()
    print(f"  1. Open this file in Chrome or Safari:")
    print(f"     {html_path}")
    print()
    print("  2. Press Cmd+P  (Print dialog)")
    print("  3. Set 'Destination' to  'Save as PDF'")
    print("  4. Set 'Paper size' to A4")
    print("  5. Set 'Margins' to Default")
    print("  6. Click Save")
    print(f"  7. Save it as:  {pdf_path}")
    print()
    print("  The HTML file is fully styled and print-ready.")
    print("=" * 60)


def main():
    config = load_config()

    manuscript_path = OUTPUTS_DIR / "manuscript.md"
    if not manuscript_path.exists():
        print("[ERROR] Run assemble_book.py first.")
        sys.exit(1)

    print("Reading manuscript …")
    md = manuscript_path.read_text(encoding="utf-8")

    print("Converting Markdown → HTML …")
    body_html = md_to_html(md)

    html_content = HTML_TEMPLATE.format(
        title=config["book_title"],
        body=body_html,
    )

    html_path = OUTPUTS_DIR / "book.html"
    html_path.write_text(html_content, encoding="utf-8")
    print(f"✅ HTML saved → {html_path}")

    pdf_path = OUTPUTS_DIR / "book.pdf"

    print("\nAttempting PDF generation …")

    if try_weasyprint(html_path, pdf_path):
        print(f"✅ PDF saved → {pdf_path}")
        return

    if try_pdfkit(html_path, pdf_path):
        print(f"✅ PDF saved → {pdf_path}")
        return

    if try_chromium(html_path, pdf_path):
        print(f"✅ PDF saved → {pdf_path}")
        return

    # All automatic methods failed — give clear manual instructions
    print_manual_instructions(html_path, pdf_path)


if __name__ == "__main__":
    main()