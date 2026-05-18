#!/usr/bin/env python3
"""
Extract all sent emails from HotHawk for CRM import.
Uses Playwright with saved browser session for API calls.
"""
import asyncio
import json
import csv
import subprocess
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright

# API Configuration
WORKSPACE_ID = "0e57d4e1-412b-4c4d-8796-042fb43affbe"
API_BASE = "https://api.hothawk.ai"
PAGE_SIZE = 100  # Fetch 100 per page for efficiency
TOTAL_EMAILS = 73872
BATCH_SIZE = 50  # Save progress every N pages

OUTPUT_DIR = Path(__file__).parent
STATE_FILE = OUTPUT_DIR / "hothawk-session.json"
PROGRESS_FILE = OUTPUT_DIR / "extraction_progress.json"


def flatten_email(thread: dict) -> dict:
    """Flatten thread data into CRM-friendly format."""
    to_recipients = thread.get("to", [])
    to_name = to_recipients[0]["name"] if to_recipients else ""
    to_email = to_recipients[0]["address"] if to_recipients else ""

    return {
        "id": thread.get("id", ""),
        "thread_id": thread.get("threadId", ""),
        "from_name": thread.get("fromName", ""),
        "from_email": thread.get("fromEmail", ""),
        "to_name": to_name,
        "to_email": to_email,
        "subject": thread.get("subject", ""),
        "sent_date": thread.get("lastSentDate", thread.get("date", "")),
        "created_at": thread.get("createdAt", ""),
        "account_id": thread.get("accountId", ""),
        "contact_id": thread.get("contactId", ""),
        "sequence_id": thread.get("sequenceId", ""),
        "is_done": thread.get("isDone", False),
        "has_draft": thread.get("hasDraft", False),
        "labels": ",".join(thread.get("labels", [])),
        "warmup_tag_id": thread.get("warmupTagId", ""),
    }


def save_progress(page_num: int, emails: list):
    """Save extraction progress to resume if needed."""
    progress = {
        "last_page": page_num,
        "total_emails": len(emails),
        "timestamp": datetime.now().isoformat(),
    }
    with open(PROGRESS_FILE, 'w') as f:
        json.dump(progress, f)


def load_progress() -> tuple:
    """Load extraction progress."""
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE) as f:
            progress = json.load(f)
        return progress.get("last_page", 0), []
    return 0, []


async def extract_all_emails():
    """Extract all sent emails using browser session."""
    all_emails = []

    # Load previous progress
    start_page, _ = load_progress()
    if start_page > 0:
        print(f"Resuming from page {start_page + 1}")

    async with async_playwright() as p:
        # Launch browser and load saved state
        browser = await p.chromium.launch(headless=True)

        # For connecting to agent-browser session, we'll use the page directly
        # The agent-browser session maintains cookies in its daemon
        context = await browser.new_context()

        # Load storage state if available
        if STATE_FILE.exists():
            with open(STATE_FILE) as f:
                state = json.load(f)
            context = await browser.new_context(storage_state=state)
            print("Loaded saved browser session")

        page = await context.new_page()

        # Navigate to verify session is valid
        print("Verifying session...")
        await page.goto("https://app.hothawk.ai/mail/sent", wait_until="networkidle")

        # Check if we're logged in
        current_url = page.url
        if "/login" in current_url:
            print("ERROR: Session expired or invalid. Please login again.")
            await browser.close()
            return []

        print(f"Session valid! Current URL: {current_url}")

        # Calculate total pages
        total_pages = (TOTAL_EMAILS + PAGE_SIZE - 1) // PAGE_SIZE
        print(f"Fetching ~{TOTAL_EMAILS} emails across ~{total_pages} pages...")
        print(f"Starting from page {start_page + 1}")

        # Fetch all pages
        for page_num in range(start_page + 1, total_pages + 1):
            url = (
                f"{API_BASE}/threads"
                f"?page={page_num}"
                f"&take={PAGE_SIZE}"
                f"&workspaceId={WORKSPACE_ID}"
                f"&folder=SENT"
                f"&isClient=false"
            )

            try:
                response = await page.evaluate(
                    """async (url) => {
                        const res = await fetch(url, {
                            credentials: 'include',
                            headers: {
                                'Accept': 'application/json',
                            }
                        });
                        if (!res.ok) throw new Error(`HTTP ${res.status}`);
                        return await res.json();
                    }""",
                    url
                )

                data = response.get("data", [])
                if not data:
                    print(f"Page {page_num}: No more data")
                    break

                for thread in data:
                    all_emails.append(flatten_email(thread))

                if page_num % 10 == 0 or page_num == 1:
                    print(f"Page {page_num}/{total_pages}: {len(all_emails)} emails collected")

                # Save progress periodically
                if page_num % BATCH_SIZE == 0:
                    save_progress(page_num, all_emails)
                    print(f"  -> Progress saved ({len(all_emails)} emails)")

                # Small delay to be respectful to the API
                await asyncio.sleep(0.05)

            except Exception as e:
                print(f"Error on page {page_num}: {e}")
                # Save progress before continuing
                save_progress(page_num - 1, all_emails)
                await asyncio.sleep(1)
                continue

        await browser.close()

    return all_emails


def save_to_csv(emails: list, filename: str = None):
    """Save emails to CSV format."""
    if not filename:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = OUTPUT_DIR / f"hothawk_sent_emails_{timestamp}.csv"

    if not emails:
        print("No emails to save")
        return

    fieldnames = list(emails[0].keys())

    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(emails)

    print(f"Saved {len(emails)} emails to {filename}")
    return filename


def save_to_json(emails: list, filename: str = None):
    """Save emails to JSON format."""
    if not filename:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = OUTPUT_DIR / f"hothawk_sent_emails_{timestamp}.json"

    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(emails, f, indent=2, ensure_ascii=False)

    print(f"Saved {len(emails)} emails to {filename}")
    return filename


async def main():
    """Main extraction workflow."""
    print("=" * 60)
    print("HotHawk Sent Email Extractor")
    print("=" * 60)

    # Extract emails
    emails = await extract_all_emails()

    if not emails:
        print("No emails extracted!")
        return

    print(f"\nExtraction complete: {len(emails)} emails")

    # Save in multiple formats
    csv_file = save_to_csv(emails)
    json_file = save_to_json(emails)

    # Clean up progress file on success
    if PROGRESS_FILE.exists():
        PROGRESS_FILE.unlink()

    print("\n" + "=" * 60)
    print("Export Summary:")
    print(f"  CSV: {csv_file}")
    print(f"  JSON: {json_file}")
    print(f"  Total emails: {len(emails)}")
    print("=" * 60)

    # Show sample
    print("\nSample records:")
    for email in emails[:5]:
        print(f"  - {email['to_name']} <{email['to_email']}>: {email['subject'][:40]}...")


if __name__ == "__main__":
    asyncio.run(main())
