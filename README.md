# GeminiArchives

A local Python utility that attaches to an authenticated Google Chrome session via the Chrome DevTools Protocol (CDP) to archive Google Gemini web conversations (`gemini.google.com/app`) as clean, structured Markdown files.

## Features

- **Authenticated CDP Attachment:** Connects to your live Chrome debug session on port `9222` using a dedicated shadow profile, avoiding WebDriver bot-detection and requiring no API tokens.
- **Full Sidebar Batch Discovery:** Scrolls the Gemini sidebar to build a deduplicated manifest of conversations, preserving query parameters (such as `?pli=1`) for reliable routing while keeping filenames clean.
- **Targeted Single & Batch Modes (`-s` / `--session`, `-f` / `--session-file`):** Archive one or more specific conversations by bare ID, ID with query string, or full URL—or load a list from a `.txt` file—bypassing sidebar discovery.
- **Upfront Target Validation & Deduplication:** Validates all CLI and file-supplied targets before connecting to Chrome, stripping UTF-8 BOMs, skipping blank lines and `#` comments, and deduplicating by session ID while preserving order.
- **Deep Upward Hydration:** Combines multi-target `scrollTop = 0` resets, synthetic `WheelEvent` dispatches, and `PageUp`/`Home` keypresses with stability debouncing so long threads hydrate back to turn `0`.
- **Dynamic Untwirling & Clean Formatting:** Expands truncated user prompts and collapsible model thought blocks (rendered as `>` blockquotes), preserves generated image placeholders, and strips UI action buttons.
- **Resilient Navigation & Idempotency:** Dismisses Deep Research split-view panels, falls back to direct `page.goto()` reloads with turn-mount waiting if an SPA click stalls, skips `0`-turn pages, and skips existing batch files on resume.

## Requirements

- **Python 3.12+** managed with [uv](https://github.com/astral-sh/uv)
- **Google Chrome**
- Dependencies (managed via `pyproject.toml` / `uv.lock`):
  - `playwright`
  - `beautifulsoup4`
  - `markdownify`
  - `rich`
  - `python-dotenv`

## Setup & Configuration

1. Clone the repository and sync dependencies:
   ```powershell
   uv sync
   ```
2. Create a `.env` file from `.env.example` (optional; defaults shown below):
   ```ini
   CDP_PORT=9222
   OUTPUT_PATH=./output
   ```

## Usage

### 1. Launch Chrome with Remote Debugging

Start a dedicated Chrome instance on port `9222` and sign in to `https://gemini.google.com/app`:

```powershell
Start-Process "chrome.exe" -ArgumentList "--remote-debugging-port=9222", "--user-data-dir=\$HOME\.chrome_debug_profile", "https://gemini.google.com/app"
```

### 2. Full Sidebar Batch Mode

Discovers all sessions in the sidebar and saves each as `<index>_<title>_<session_id_prefix>.md` in `OUTPUT_PATH` (skipping files that already exist):

```powershell
uv run python archive_gemini_v2.py
```

### 3. Targeted Mode (`-s` / `--session` and `-f` / `--session-file`)

Targets one or more specific conversations directly, bypassing sidebar discovery and writing `SINGLE_<title>_<session_id_prefix>.md` (overwriting in place on re-runs):

```powershell
# Single session (bare ID, ID with query string, or full URL)
uv run python archive_gemini_v2.py --session 10f31cd8544b4191
uv run python archive_gemini_v2.py --session "10f31cd8544b4191?pli=1"
uv run python archive_gemini_v2.py --session "https://gemini.google.com/app/10f31cd8544b4191?pli=1"

# Multiple sessions inline
uv run python archive_gemini_v2.py --session "10f31cd8544b4191?pli=1" "ee1e8312121eaa08?pli=1"

# Batch list from a .txt file (one ID or URL per line; blank lines and # comments ignored)
uv run python archive_gemini_v2.py --session-file sessions.txt

# Combine inline targets and a file (inline targets run first, duplicates skipped)
uv run python archive_gemini_v2.py -s 10f31cd8544b4191 -f sessions.txt
```

Multi-target runs continue past individual failures, pause `1200 ms` between sessions, and print a final `succeeded/total` summary. Run `uv run python archive_gemini_v2.py --help` to view all CLI options.

## Notes

- Output files are written to `./output/` by default (ignored by Git via `.gitignore`).
- Stop a running batch cleanly in the terminal with `Ctrl + C`; existing files in `output/` will be skipped on the next full-sidebar batch run.