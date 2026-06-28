# ✨ Markdown Magic — a drag-and-drop web UI for MarkItDown

A small, cute local Flask app that plugs into
[MarkItDown](https://github.com/microsoft/markitdown): drag & drop files (or a
whole folder), pick the output `.md` name, preview the rendered Markdown, and
download one file, all of them as a zip, or merged into a single `.md`. For PDFs
whose text can't be extracted (fonts with no Unicode map), it can fall back to
vision OCR — with a cost estimate first.

This is a **separate add-on**. It does not bundle MarkItDown; `run.sh` clones it
for you on first run (or reuses an existing checkout — see Prerequisites).

## Prerequisites

1. **Python `>=3.10,<3.14`** (MarkItDown's `magika` dep has no 3.14 wheel yet).
   On macOS: `brew install python@3.12` — `run.sh` picks it up automatically.
2. **Git** (so `run.sh` can clone MarkItDown). That's it — no manual clone
   needed:

   ```bash
   git clone git@github.com:wxlim1012/mdExtension.git
   cd mdExtension
   ./run.sh            # clones microsoft/markitdown into ./markitdown for you
   ```

   On first run the script clones MarkItDown into `./markitdown` (git-ignored).
   If you already have a checkout, it's reused: `run.sh` searches `./markitdown`,
   `../markitdown`, `../../markitdown`, `~/Documents/markitdown`, and the parent
   dir. If yours lives elsewhere, set `MARKITDOWN_DIR=/path/to/markitdown`.

## Quick start

```bash
cd mdExtension      # this repo
./run.sh
```

The script:

1. Creates a local `.venv` on first run (preferring Python 3.12).
2. Clones MarkItDown into `./markitdown` if missing (or finds your existing
   checkout) and installs it (editable) + Flask + OpenAI.
3. Loads `OPENAI_API_KEY` from `./.env` (or the MarkItDown repo's `.env`) if
   present — this enables OCR. **Optional**; the app works fully without it.
4. Starts the server and opens **http://127.0.0.1:5001** in your browser.

Press **Ctrl+C** to stop.

> Port 5001 is used because macOS AirPlay Receiver squats on 5000.
> Override with `MARKITDOWN_PORT=8080 ./run.sh`.

To enable OCR, create a `.env` in this folder:

```bash
echo 'OPENAI_API_KEY=sk-...' > .env
```

## How to use the web app

1. **Drop 💧** — drag files **or a whole folder** onto the sparkly drop zone
   (*"THROW YOUR PDF HERE AND SEE THE MAGIC"*), or click to browse, or use
   **📁 …or pick a whole folder**. Folders are read recursively (hidden/junk
   files like `.DS_Store` are skipped). Everything converts as it lands, with a
   little confetti burst when it's done. 🎉
2. **Rename ✏️** — every converted file gets a *save as* box. Type whatever you
   like; `.md` is appended automatically if you leave it off.
3. **Preview 👀** — each file has two tabs: **Preview** (the Markdown rendered
   nicely, with headings/tables/lists) and **Source** (the raw `.md` text).
4. **Download 💾** — **💾 Download** a single file, or **💾 Download all (.zip)**
   to grab everything in one bundle.
5. **Clear 🧹** — empties the list (it never touches files on your disk).

Supported inputs are everything MarkItDown handles: PDF, Word, PowerPoint, Excel,
images, audio, HTML, CSV/JSON/XML, ZIP, EPub, and more.

There is no hard limit on how many files you can convert in one batch (hundreds
work fine). The practical ceiling is memory: each file is read into RAM and all
converted Markdown is held in the browser, so very large or very numerous files
can get slow.

## OCR for garbled / scanned PDFs

Plain text extraction can't recover glyphs from PDFs that embed subsetted fonts
with no `ToUnicode` map (common in Notion / design-tool exports) — you get
`(cid:NN)` tokens instead of text. The app **detects this automatically** and
re-converts by rendering each page to an image and reading it with a vision model.

**The key is paired via `.env` — no typing needed in the UI.** Put
`OPENAI_API_KEY=sk-...` in `../.env` (repo root) or `webapp/.env`; `run.sh` loads
it and the header shows **🔮 Magic OCR: paired & ready**. (Default vision model
is `gpt-4o`.) If no key is paired, the badge shows **not paired** and garbled
files just show a gentle warning.

**Free first, cost-confirmed second — nothing is spent without your OK:**

1. Every file first converts with **plain local extraction** — no API key used,
   no cost. This is the default for single files and folders alike.
2. Afterward, any PDFs that came out unreadable (or all PDFs, if you ticked
   **always use ✨ OCR on PDFs**) trigger a **cost-estimate popup** showing the
   file count, total pages, approximate tokens, and an estimated **$** cost.
3. Only when you click **✨ Yes, do magic!** are page images sent for OCR. Click
   **No thanks 🙅‍♀️** and the plain results are kept. Individual garbled files
   also have a per-file *Re-do with OCR* button (also cost-confirmed).

The estimate uses a rough `~$0.013/page` (~2,300 tokens/page) gpt-4o-class
figure — tweak `OCR_USD_PER_PAGE` / `OCR_TOKENS_PER_PAGE` in `index.html` if your
pricing differs.

> ⚠ OCR sends page images over the network to the provider — it is not a purely
> local operation, and it bills **per page** (an 18-page PDF = 18 vision calls).

## Files

- `run.sh` — venv setup, `.env` loading, launch, and browser open.
- `app.py` — Flask server (`/convert`, `/zip`).
- `ocr.py` — page rendering (`pypdfium2`) + vision OCR (`openai`).
- `templates/index.html` — single-page UI.
