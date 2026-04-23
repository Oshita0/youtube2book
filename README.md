# YouTube to Book Pipeline: Building LLMs from Scratch

This repository contains an automated, end-to-end Python pipeline that converts a YouTube lecture series into a fully formatted, textbook-quality PDF. 

## ⚙️ Prerequisites

Because this pipeline uses local AI generation to avoid API costs and ensure privacy, you **must** have Ollama installed and running on your machine.

1. Install [Ollama](https://ollama.com/)
2. Open your terminal and pull the Llama 3 model:
   `ollama run llama3`
3. Ensure the Ollama app is running in the background.
4. Python 3.10+ is required.

## 🚀 Installation

1. Clone this repository.
2. Install the required Python packages:
   `pip install -r requirements.txt`

## 🛠️ How to Reproduce the Book

Run the pipeline scripts in the following order from the root directory:

**1. Fetch the Playlist Metadata & Transcripts**
This step fetches the transcript from the palylist itself 
'python pipeline/fetch_transcripts.py`


**2. Clean the Transcripts**
`python pipeline/clean_transcripts.py`

**3. Generate the Chapters (AI Generation)**
This step sends the cleaned transcripts to local Ollama. It may take some time depending on your hardware.
`python pipeline/generate_chapters.py`

**4. Assemble the Manuscript**
Stitches the generated Markdown chapters into a single file with a Table of Contents.
`python pipeline/assemble_book.py`

**5. Render the PDF**
Converts the assembled Markdown into a finalized PDF eBook.
`python pipeline/render_pdf.py`

The final book will be saved in the `outputs/` folder as `book.pdf`.