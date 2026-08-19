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


def sanitize_filename(name: str) -> str:
    """Sanitises conversation titles for safe cross-platform file naming."""
    cleaned = re.sub(r'[\\/*?:"<>|]', "", name).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    return cleaned[:80] if cleaned else "untitled_session"


def get_browser_session(playwright_instance):
    """Attaches to the active Chrome debugging instance and finds the Gemini tab."""
    try:
        browser = playwright_instance.chromium.connect_over_cdp(
            f"http://localhost:{CDP_PORT}"
        )
        context = browser.contexts[0]
        page = None
        for p in context.pages:
            if "gemini.google.com" in p.url:
                page = p
                break
        if not page:
            page = context.pages[0] if context.pages else context.new_page()
        return browser, page
    except Exception as exc:
        console.log(
            f"[bold red]Defensive Exit: Unable to connect on port {CDP_PORT}: {exc}[/bold red]"
        )
        console.log(
            "[yellow]Ensure Chrome is running with: chrome.exe --remote-debugging-port=9222[/yellow]"
        )
        sys.exit(1)


def discover_sidebar_conversations(page, max_scroll_attempts: int = 35):
    """Discovers all available chat sessions by scrolling the sidebar container."""
    console.log(
        "[cyan]Scanning and scrolling sidebar to discover conversation sessions...[/cyan]"
    )

    menu_button = page.locator(
        "button[aria-label*='Main menu'], button[aria-label*='side nav']"
    ).first
    if menu_button.is_visible():
        try:
            menu_button.click(timeout=800)
            page.wait_for_timeout(400)
        except Exception:
            pass

    last_count = 0
    stable_cycles = 0
    for _ in range(max_scroll_attempts):
        page.evaluate(
            """() => {
            const containers = [
                document.querySelector('side-navigation-v2'),
                document.querySelector('nav'),
                document.querySelector('.side-nav-container'),
                document.querySelector('div[class*="side-nav"]'),
                document.querySelector('div[class*="history"]')
            ];
            for (const el of containers) {
                if (el && el.scrollHeight > el.clientHeight) {
                    el.scrollTop = el.scrollHeight;
                }
            }
        }"""
        )
        page.wait_for_timeout(700)
        links = page.locator("a[href*='/app/']")
        current_count = links.count()

        if current_count == last_count and current_count > 0:
            stable_cycles += 1
            if stable_cycles >= 3:
                break
        else:
            stable_cycles = 0
            last_count = current_count

    manifest = []
    seen_ids = set()
    links = page.locator("a[href*='/app/']")

    for i in range(links.count()):
        link = links.nth(i)
        href = link.get_attribute("href") or ""
        session_id = href.split("/")[-1].strip()

        if session_id and session_id != "app" and session_id not in seen_ids:
            seen_ids.add(session_id)
            title = link.inner_text().strip().split("\n")[0]
            manifest.append((session_id, title if title else "Untitled Session"))

    console.log(
        f"[green]Discovered {len(manifest)} unique conversations in the sidebar manifest.[/green]"
    )
    return manifest


# =====================================================================
# INSERTION POINT: Deep Research & Side Panel Navigation Guards
# =====================================================================


def dismiss_side_panels_and_modals(page) -> None:
    """Closes any open split-view panes, report drawers, or overlay modals."""
    js_dismiss_script = """
    () => {
        const closeButtons = document.querySelectorAll(`
            button[aria-label*='Close'],
            button[aria-label*='close'],
            button:has(mat-icon:has-text('close')),
            button:has(mat-icon:has-text('arrow_back')),
            [data-test-id*='close-panel']
        `);
        closeButtons.forEach(btn => {
            if (!btn.closest('side-navigation-v2') && !btn.closest('nav') && btn.offsetParent !== null) {
                try { btn.click(); } catch(e) {}
            }
        });
    }
    """
    try:
        page.evaluate(js_dismiss_script)
        page.wait_for_timeout(400)
    except Exception:
        pass


def navigate_to_session_safely(page, session_id: str) -> bool:
    """Safely navigates to a session, dismissing split-views and falling back to direct URL transitions if clicks fail."""
    dismiss_side_panels_and_modals(page)

    # Strategy 1: In-DOM Sidebar Anchor Click
    try:
        clicked = page.evaluate(
            f"""() => {{
            const target = document.querySelector("a[href*='{session_id}']");
            if (target) {{
                target.click();
                return true;
            }}
            return false;
        }}"""
        )
        if clicked:
            page.wait_for_timeout(1500)
    except Exception:
        pass

    # Strategy 2: URL Verification and Fallback Navigation
    if session_id not in page.url:
        console.log(
            f"[yellow]SPA click intercepted. Forcing direct route transition to {session_id}...[/yellow]"
        )
        page.goto(
            f"https://gemini.google.com/app/{session_id}",
            wait_until="domcontentloaded",
            timeout=30000,
        )
        page.wait_for_timeout(2000)

    return session_id in page.url


# =====================================================================


def hydrate_full_conversation_dom(page, max_cycles: int = 40) -> None:
    """Executes multi-strategy upward scrolling to force lazy-loading of all historical turns."""
    console.log(
        "[cyan]Executing robust upward pre-scroll for complete turn hydration...[/cyan]"
    )
    last_count = 0
    stable_cycles = 0

    try:
        page.locator("user-query, model-response, main").first.click(
            timeout=1000
        )
    except Exception:
        pass

    for _ in range(max_cycles):
        current_count = page.locator("user-query, model-response").count()

        page.evaluate(
            """() => {
            const scrollables = [
                document.querySelector('infinite-scroller'),
                document.querySelector('main'),
                document.querySelector('.conversation-container'),
                document.querySelector('div[class*="chat-history"]'),
                document.scrollingElement,
                document.documentElement,
                document.body
            ];
            scrollables.forEach(el => {
                if (el) {
                    el.scrollTop = 0;
                    el.dispatchEvent(new WheelEvent('wheel', { deltaY: -600, bubbles: true }));
                }
            });
            window.scrollTo(0, 0);
        }"""
        )

        page.keyboard.press("PageUp")
        page.wait_for_timeout(800)

        if current_count == last_count and current_count > 0:
            stable_cycles += 1
            if stable_cycles >= 4:
                break
        else:
            stable_cycles = 0
            last_count = current_count

    console.log(
        f"[green]DOM turn hydration complete. Total turns detected: {last_count}[/green]"
    )


def expand_all_chat_elements(page) -> int:
    """Expands truncated user prompts and collapsible model reasoning blocks."""
    js_expansion_script = """
    () => {
        let count = 0;
        
        // 1. Expand truncated user prompts
        const promptExpanders = document.querySelectorAll(`
            user-query button,
            .user-query-container button,
            expandable-text button,
            button[aria-label*='Expand'],
            button[aria-label*='Show more'],
            button[aria-label*='Read more'],
            button:has(mat-icon:has-text('expand_more')),
            button:has(mat-icon:has-text('keyboard_arrow_down'))
        `);
        
        promptExpanders.forEach(el => {
            try {
                if (el.offsetParent !== null) {
                    el.click();
                    count++;
                }
            } catch(e) {}
        });

        // 2. Expand model reasoning containers and thought blocks
        const modelExpanders = document.querySelectorAll(`
            model-response button[aria-expanded='false'],
            model-response mat-expansion-panel-header[aria-expanded='false'],
            div.thought-container button,
            div[class*='thought'] button,
            [data-test-id*='thought-process-toggle'][aria-expanded='false']
        `);

        modelExpanders.forEach(el => {
            try {
                if (el.offsetParent !== null) {
                    el.click();
                    count++;
                }
            } catch(e) {}
        });

        return count;
    }
    """
    try:
        expanded_count = page.evaluate(js_expansion_script)
        page.wait_for_timeout(600)
        return expanded_count
    except Exception:
        return 0


def extract_conversation_markdown(page) -> str:
    """Extracts structured turns from the DOM, labels thinking processes, and parses cleanly into Markdown."""
    js_extract_script = """
    () => {
        const turns = [];
        const elements = document.querySelectorAll('user-query, model-response, div.conversation-container > div');
        
        elements.forEach(el => {
            const isUser = el.tagName.toLowerCase() === 'user-query' || el.classList.contains('user-query') || el.querySelector('user-query');
            const isModel = el.tagName.toLowerCase() === 'model-response' || el.classList.contains('model-response') || el.querySelector('model-response');
            
            if (isUser) {
                turns.push({ role: 'User', html: el.innerHTML });
            } else if (isModel) {
                turns.push({ role: 'Model', html: el.innerHTML });
            }
        });

        if (turns.length === 0) {
            const main = document.querySelector('infinite-scroller') || document.querySelector('main') || document.body;
            return [{ role: 'Raw', html: main.innerHTML }];
        }

        return turns;
    }
    """
    turns_data = page.evaluate(js_extract_script)
    markdown_output = []

    for turn in turns_data:
        role = turn.get("role", "Content")
        soup = BeautifulSoup(turn.get("html", ""), "html.parser")

        # 1. Transform thinking processes to blockquotes
        thought_blocks = soup.select(
            "div.thought-container, mat-expansion-panel, [data-test-id*='thought'], div[class*='thought']"
        )
        for tb in thought_blocks:
            thought_text = tb.get_text(separator="\n", strip=True)
            if thought_text:
                bq = soup.new_tag("blockquote")
                bq_title = soup.new_tag("strong")
                bq_title.string = "Thinking Process:"
                bq.append(bq_title)
                bq.append(soup.new_tag("br"))
                p_tag = soup.new_tag("p")
                p_tag.string = thought_text
                bq.append(p_tag)
                tb.replace_with(bq)

        # 2. Preserve generated image placeholders
        for img in soup.find_all("img"):
            alt_text = img.get("alt", "").strip()
            src_url = img.get("src", "").strip()
            title_text = img.get("title", "").strip()
            img_id = (
                img.get("data-image-id")
                or img.get("data-id")
                or alt_text
                or "Generated Image"
            )

            if (
                "googleusercontent" in src_url
                or "blob:" in src_url
                or "data:image" in src_url
            ):
                label = (
                    title_text
                    if title_text
                    else (alt_text if alt_text else f"Image ID: {img_id}")
                )
                placeholder = soup.new_tag("p")
                placeholder.string = f"🖼️ **[Generated Image: {label}]**"
                img.replace_with(placeholder)

        # 3. Surgical action button stripping
        for action_btn in soup.select(
            "button[aria-label*='Copy'], button[aria-label*='Good response'], button[aria-label*='Bad response'], button[aria-label*='Share'], button[aria-label*='Modify']"
        ):
            action_btn.decompose()

        for tag in soup(["script", "style", "mat-icon", "nav"]):
            tag.decompose()

        turn_md = md(
            str(soup),
            heading_style="ATX",
            bullets="-",
            code_language="python",
        ).strip()

        if turn_md:
            if role == "User":
                markdown_output.append(f"### User\n\n{turn_md}\n")
            elif role == "Model":
                markdown_output.append(f"### Gemini\n\n{turn_md}\n")
            else:
                markdown_output.append(f"{turn_md}\n")

    return "\n---\n\n".join(markdown_output)


def run_pipeline() -> None:
    """Main batch orchestration pipeline."""
    with sync_playwright() as p:
        console.log(
            f"[cyan]Attaching to live Chrome session via CDP port {CDP_PORT}...[/cyan]"
        )
        _, page = get_browser_session(p)

        if "gemini.google.com" not in page.url:
            console.log(
                "[cyan]Navigating active tab to Gemini interface...[/cyan]"
            )
            page.goto(
                "https://gemini.google.com/app",
                wait_until="domcontentloaded",
                timeout=60000,
            )
            page.wait_for_timeout(2000)

        manifest = discover_sidebar_conversations(page)
        if not manifest:
            console.log(
                "[bold yellow]No conversation links found in the sidebar.[/bold yellow]"
            )
            return

        total_sessions = len(manifest)
        console.log(
            f"[bold green]Starting batch extraction for {total_sessions} conversations...[/bold green]\n"
        )

        for index, (session_id, title) in enumerate(manifest, start=1):
            safe_title = sanitize_filename(title)
            output_filename = f"{index:04d}_{safe_title}_{session_id[:8]}.md"
            output_path = OUTPUT_DIR / output_filename

            if output_path.exists():
                console.log(
                    f"[yellow][{index}/{total_sessions}] Skipping existing archive:[/yellow] {output_filename}"
                )
                continue

            console.log(
                f"[cyan][{index}/{total_sessions}] Processing:[/cyan] '{title}' ({session_id})"
            )

            # Defensive Navigation Call
            nav_success = navigate_to_session_safely(page, session_id)
            if not nav_success:
                console.log(
                    f"[red]Failed to verify navigation state for {session_id}. Skipping...[/red]"
                )
                continue

            # Hydrate turns and untwirl collapsible elements
            hydrate_full_conversation_dom(page)
            expanded_elements = expand_all_chat_elements(page)
            if expanded_elements > 0:
                console.log(
                    f"[dim]Expanded {expanded_elements} collapsible element(s).[/dim]"
                )

            # Extract turns and write Markdown
            conversation_markdown = extract_conversation_markdown(page)
            document = (
                f"# {title}\n\n"
                f"- **Session ID:** `{session_id}`\n"
                f"- **Archive Date:** {time.strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"- **Mode:** Automated Scoped Turn Extraction\n\n"
                f"---\n\n"
                f"{conversation_markdown}\n"
            )

            output_path.write_text(document, encoding="utf-8")
            console.log(
                f"[green]Successfully saved:[/green] {output_filename}"
            )

            # Single-tab RAM cooldown
            page.wait_for_timeout(1200)

        console.log(
            "\n[bold green]Archival run complete. All historical turns saved to output directory.[/bold green]"
        )


if __name__ == "__main__":
    run_pipeline()
    