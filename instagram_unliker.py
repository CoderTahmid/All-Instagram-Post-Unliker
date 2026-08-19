"""
Instagram Auto-Unliker Script (Playwright)
===========================================
This script automatically unlikes all posts on your Instagram account by navigating to
the official Instagram Activity page: https://www.instagram.com/your_activity/interactions/likes/

Safeguards built-in:
- Persistent browser session (saves login so you don't need to re-log in every time)
- Visible non-headless browser window for easy monitoring
- Humanized jittered delays between clicks and batches to avoid rate-limiting / action blocks
- Auto-scroll and retry logic when dynamic content loads
"""

import os
import re
import sys
import time
import random
from typing import List
from playwright.sync_api import sync_playwright, Page, TimeoutError as PlaywrightTimeoutError

# ==================== CONFIGURATION ====================
TARGET_URL = "https://www.instagram.com/your_activity/interactions/likes/"
SESSION_DIR = os.path.abspath("./instagram_session")

# Batching & Timing Safeguards (adjust if needed)
BATCH_SIZE = 12                     # Number of posts to select per batch (10-15 recommended)
MIN_CLICK_DELAY = 0.8               # Minimum delay between individual clicks (seconds)
MAX_CLICK_DELAY = 1.8               # Maximum delay between individual clicks (seconds)
MIN_BATCH_PAUSE = 3.5               # Minimum pause between batches (seconds)
MAX_BATCH_PAUSE = 6.0               # Maximum pause between batches (seconds)
MAX_POSTS_TO_UNLIKE = 0             # 0 = Unlimited (unlike everything until finished)
MAX_LOADING_RETRIES = 12            # Retry loading posts for up to roughly two minutes
LOADING_RETRY_DELAY = 10             # Seconds between loading retries
# =======================================================


def random_sleep(min_sec: float, max_sec: float):
    """Sleep for a random float duration between min_sec and max_sec."""
    duration = random.uniform(min_sec, max_sec)
    time.sleep(duration)


def log(msg: str, level: str = "INFO"):
    """Formatted console logger with timestamp."""
    timestamp = time.strftime("%H:%M:%S")
    print(f"[{timestamp}] [{level}] {msg}")


def wait_for_user_login(page: Page):
    """Checks if user needs to log into Instagram and waits for manual login completion."""
    try:
        page.goto(TARGET_URL, wait_until="domcontentloaded", timeout=30000)
    except Exception:
        pass
    random_sleep(2, 3)

    current_url = page.url
    log(f"Opened page: {current_url}")

    if "accounts/login" in current_url or page.locator("input[name='username']").count() > 0:
        log("Instagram login detected. Please log into your account in the browser window.", "ACTION REQUIRED")
        log("Include any 2FA or security prompts if asked by Instagram.", "INFO")
        log("After logging in, ensure you navigate to the Likes page:", "INFO")
        log(f" -> {TARGET_URL}", "INFO")
        input("\n>>> PRESS ENTER HERE IN THE TERMINAL ONCE LOGGED IN & ON THE LIKES PAGE <<<\n")

    # Double check URL after user prompt
    if "your_activity/interactions/likes" not in page.url:
        log("Navigating to Likes activity page...", "INFO")
        try:
            page.goto(TARGET_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception:
            pass
        random_sleep(2, 3)


def is_select_mode_active(page: Page) -> bool:
    """Checks if multi-selection mode is currently active on the page."""
    # When select mode is active, the top button says 'Cancel' or 'Deselect',
    # or the bottom 'Unlike' bar is visible.
    active_indicators = [
        "span:text-is('Cancel')",
        "button:has-text('Cancel')",
        "div[role='button']:has-text('Cancel')",
        "span:text-is('Deselect')",
        "button:has-text('Unlike')",
    ]
    for sel in active_indicators:
        try:
            elem = page.locator(sel).first
            if elem.is_visible():
                return True
        except Exception:
            continue
    return False


def click_select_mode(page: Page) -> bool:
    """Enables multi-selection mode if not already active. Ignores 'Sort & filter'."""
    if is_select_mode_active(page):
        log("Select mode is already active ('Cancel' button visible).", "INFO")
        return True

    # Selectors strictly for the 'Select' button, explicitly excluding 'Sort & filter'
    select_selectors = [
        "span:text-is('Select')",
        "button:text-is('Select')",
        "div[role='button']:text-is('Select')",
        "button:has-text('Select'):has-not-text('Sort'):has-not-text('Filter')",
        "span:has-text('Select'):has-not-text('Sort'):has-not-text('Filter')",
    ]

    for selector in select_selectors:
        try:
            elems = page.locator(selector).all()
            for elem in elems:
                if elem.is_visible():
                    text = elem.inner_text().strip()
                    # Explicitly guard against 'Sort & filter' button
                    if "sort" in text.lower() or "filter" in text.lower():
                        continue
                    if text == "Select" or "select" in text.lower():
                        elem.click()
                        log("Clicked 'Select' button to enable multi-select mode.", "SUCCESS")
                        random_sleep(1.5, 2.5)
                        return True
        except Exception:
            continue

    # Re-verify if select mode became active
    return is_select_mode_active(page)


def get_selectable_post_elements(page: Page) -> List:
    """Finds all post tiles/grid elements currently visible on the Likes page."""
    possible_selectors = [
        "a[href*='/p/']",
        "a[href*='/reel/']",
        "main div._aagw",
        "main div._aagv",
        "main article img",
    ]

    found_elements = []
    for sel in possible_selectors:
        elements = page.locator(sel).all()
        if len(elements) > 0:
            found_elements = elements
            break

    if not found_elements:
        found_elements = page.locator("main img").all()

    # Filter out any non-post UI controls (like header buttons, filter options, etc.)
    valid_posts = []
    for elem in found_elements:
        try:
            if not elem.is_visible():
                continue
            text = elem.inner_text().strip().lower()
            # Ignore buttons with header/filter text
            if any(k in text for k in ["sort", "filter", "select", "cancel", "deselect", "likes"]):
                continue
            valid_posts.append(elem)
        except Exception:
            continue

    return valid_posts


def perform_unlike_batch(page: Page, batch_size: int) -> int:
    """
    Selects up to batch_size posts, clicks Unlike, confirms dialog, and returns count of unliked posts.
    """
    post_elements = get_selectable_post_elements(page)
    if not post_elements:
        return 0

    log(f"Found {len(post_elements)} post grid items visible on page.")

    selected_count = 0
    for i, post_elem in enumerate(post_elements):
        if selected_count >= batch_size:
            break

        try:
            if post_elem.is_visible():
                post_elem.scroll_into_view_if_needed()
                post_elem.click()
                selected_count += 1
                log(f"  [+] Selected post item #{selected_count} / {batch_size}")
                random_sleep(MIN_CLICK_DELAY, MAX_CLICK_DELAY)
        except Exception as e:
            log(f"Could not click post item #{i+1}: {e}", "WARNING")
            continue

    if selected_count == 0:
        return 0

    # Step 3: Find and click bottom "Unlike" action button
    unlike_button_selectors = [
        "button:has-text('Unlike')",
        "span:has-text('Unlike')",
        "div[role='button']:has-text('Unlike')",
    ]

    clicked_unlike_bar = False
    for sel in unlike_button_selectors:
        try:
            btn = page.locator(sel).first
            if btn.is_visible():
                # Make sure we don't accidentally click something else
                btn_text = btn.inner_text().strip().lower()
                if "unlike" in btn_text:
                    btn.click()
                    log(f"Clicked bottom 'Unlike' bar button (for {selected_count} items).", "INFO")
                    clicked_unlike_bar = True
                    random_sleep(1.5, 2.5)
                    break
        except Exception:
            continue

    if not clicked_unlike_bar:
        log("Could not find bottom 'Unlike' button after selecting posts.", "WARNING")
        return 0

    # Step 4: Confirm Modal Dialog
    # Instagram shows a modal popup asking "Unlike these posts?" with an "Unlike" button inside div[role='dialog']
    dialog_unlike_selectors = [
        "div[role='dialog'] button:has-text('Unlike')",
        "div[role='dialog'] span:has-text('Unlike')",
        "button:has-text('Unlike'):has-not(span:has-text('Select'))",
    ]

    confirmed_modal = False
    for sel in dialog_unlike_selectors:
        try:
            confirm_btn = page.locator(sel).last
            if confirm_btn.is_visible():
                confirm_btn.click()
                log("Confirmed Unlike in pop-up modal dialog.", "SUCCESS")
                confirmed_modal = True
                random_sleep(2.5, 4.0)
                break
        except Exception:
            continue

    if not confirmed_modal:
        # Fallback click on any visible button with 'Unlike' text inside dialog
        try:
            fallback_btn = page.get_by_role("button", name=re.compile(r"^Unlike$", re.I)).last
            if fallback_btn.is_visible():
                fallback_btn.click()
                log("Confirmed Unlike via fallback button.", "SUCCESS")
                confirmed_modal = True
                random_sleep(2.5, 4.0)
        except Exception as e:
            log(f"Modal confirmation failed: {e}", "WARNING")

    if confirmed_modal:
        return selected_count
    return 0


def main():
    print("\n" + "=" * 60)
    print("      INSTAGRAM AUTOMATIC UNLIKER (PLAYWRIGHT)")
    print("=" * 60 + "\n")

    os.makedirs(SESSION_DIR, exist_ok=True)
    log(f"User browser session directory: {SESSION_DIR}")

    with sync_playwright() as p:
        log("Launching browser (non-headless mode)...")
        context = p.chromium.launch_persistent_context(
            user_data_dir=SESSION_DIR,
            headless=False,
            viewport={"width": 1280, "height": 900},
            args=[
                "--disable-notifications",
                "--mute-audio",
                "--no-sandbox"
            ]
        )

        page = context.pages[0] if context.pages else context.new_page()

        try:
            # 1. Login check and navigation
            wait_for_user_login(page)

            log("Starting automated unliking process...", "START")
            total_unliked = 0
            consecutive_empty_runs = 0
            max_empty_runs = 4
            loading_retries = 0

            while True:
                if MAX_POSTS_TO_UNLIKE > 0 and total_unliked >= MAX_POSTS_TO_UNLIKE:
                    log(f"Reached user defined limit of {MAX_POSTS_TO_UNLIKE} unliked posts.", "FINISHED")
                    break

                # Ensure 'Select' mode is enabled (won't re-click if 'Cancel' is already visible)
                select_active = click_select_mode(page)

                if not select_active:
                    loading_retries += 1
                    log(
                        f"Could not activate 'Select' mode; posts may still be loading "
                        f"({loading_retries}/{MAX_LOADING_RETRIES}). Retrying...",
                        "INFO",
                    )
                    page.evaluate("window.scrollBy(0, 800)")
                    random_sleep(LOADING_RETRY_DELAY, LOADING_RETRY_DELAY + 2)
                    if loading_retries >= MAX_LOADING_RETRIES:
                        log("Refreshing the Likes page after an extended loading delay...", "INFO")
                        try:
                            page.reload(wait_until="domcontentloaded", timeout=30000)
                        except Exception as e:
                            log(f"Could not refresh the Likes page: {e}", "WARNING")
                        random_sleep(5, 8)
                        loading_retries = 0
                    continue

                # Perform one batch of unliking
                unliked_in_batch = perform_unlike_batch(page, BATCH_SIZE)

                if unliked_in_batch > 0:
                    total_unliked += unliked_in_batch
                    consecutive_empty_runs = 0
                    loading_retries = 0
                    log(f"Progress: Total posts unliked so far = {total_unliked}", "PROGRESS")

                    # Pause between batches to protect account
                    batch_pause = random.uniform(MIN_BATCH_PAUSE, MAX_BATCH_PAUSE)
                    log(f"Pausing for {batch_pause:.1f} seconds between batches...", "PAUSE")
                    time.sleep(batch_pause)

                    # Scroll down to load remaining liked posts
                    page.evaluate("window.scrollBy(0, 600)")
                    random_sleep(2, 3)
                else:
                    consecutive_empty_runs += 1
                    log(f"No posts unliked in this pass ({consecutive_empty_runs}/{max_empty_runs}). Scrolling down...", "INFO")
                    page.evaluate("window.scrollBy(0, 1000)")
                    random_sleep(3, 4)

                    if consecutive_empty_runs >= max_empty_runs:
                        loading_retries += 1
                        log(
                            "No batch completed; waiting for Instagram to load more posts "
                            f"({loading_retries}/{MAX_LOADING_RETRIES})...",
                            "INFO",
                        )
                        if loading_retries >= MAX_LOADING_RETRIES:
                            log("Refreshing the Likes page after repeated empty batches...", "INFO")
                            try:
                                page.reload(wait_until="domcontentloaded", timeout=30000)
                            except Exception as e:
                                log(f"Could not refresh the Likes page: {e}", "WARNING")
                            random_sleep(5, 8)
                            loading_retries = 0
                        consecutive_empty_runs = 0

            log(f"\n[SUMMARY] Successfully unliked {total_unliked} posts!", "SUCCESS")
            log("Session finished. You can close the browser window now.", "INFO")
            input("\n>>> Press ENTER to exit and close the browser <<<\n")

        except KeyboardInterrupt:
            log("Process interrupted by user (Ctrl+C). Exiting safely...", "WARNING")
        except Exception as e:
            log(f"An unexpected error occurred: {e}", "ERROR")
        finally:
            try:
                context.close()
                log("Browser closed successfully.")
            except Exception:
                pass


if __name__ == "__main__":
    main()
