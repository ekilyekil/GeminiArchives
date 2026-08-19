import os
from pathlib import Path
import re
import sys
import time
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from markdownify import markdownify as md
from playwright.sync_api import sync_playwright
from rich.console import Console

# Initialise Console & Environment
console = Console()
load_dotenv()

# Section A.2 / Module 1.3 Pathlib Boilerplate
BASE_DIR = Path(__file__).resolve().parent
INPUT_DIR = BASE_DIR / "input"
OUTPUT_DIR = Path(os.getenv("OUTPUT_PATH", BASE_DIR / "output")).resolve()
CDP_PORT = int(os.getenv("CDP_PORT", "9222"))

# Defensive Scaffolding
INPUT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def hydrate_full_conversation_dom(page, max_cycles: int = 30) -> None:
    """Scrolls upward continuously until message node count stabilises."""
    console.log(
        "[cyan]Executing upward pre-scroll for complete turn hydration...[/cyan]"
    )
    last_count = 0
    stable_cycles = 0

    for _ in range(max_cycles):
        current_count = page.locator("user-query, model-response").count()
        page.evaluate(
            """() => {
            const scroller = document.querySelector('infinite-scroller') || document.querySelector('main') || window;
            if (scroller === window) {
                window.scrollTo(0, 0);
            } else {
                scroller.scrollTop = 0;
            }
        }"""
        )
        page.wait_for_timeout(600)  # Settle time for lazy-loaded turns

        if current_count == last_count and current_count > 0:
            stable_cycles += 1
            if stable_cycles >= 3:
                break
        else:
            stable_cycles = 0
            last_count = current_count

    console.log(
        f"[green]DOM fully hydrated with {last_count} active turn nodes.[/green]"
    )

def get_browser_session(playwright_instance):
    """Enforces single-tab workflow and attaches cleanly via CDP."""
    try:
        browser = playwright_instance.chromium.connect_over_cdp(
            f"http://localhost:{CDP_PORT}"
        )
        context = browser.contexts[0]
        page = context.pages[0] if context.pages else context.new_page()
        return browser, page
    except Exception as exc:
        console.log(
            f"[bold red]Defensive Exit: Unable to connect to Chrome on port {CDP_PORT}: {exc}[/bold red]"
        )
        console.log(
            "[yellow]Ensure Chrome is running with: chrome.exe --remote-debugging-port=9222[/yellow]"
        )
        sys.exit(1)

            