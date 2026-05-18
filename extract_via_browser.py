#!/usr/bin/env python3
"""
Extract all sent emails from HotHawk using browser's authenticated session.
Uses Playwright MCP to run JavaScript in the browser and fetch API data.
"""
import asyncio
import json
import csv
from datetime import datetime
from pathlib import Path
import sys

OUTPUT_DIR = Path(__file__).parent
WORKSPACE_ID = "0e57d4e1-412b-4c4d-8796-042fb43affbe"
API_BASE = "https://api.hothawk.ai"
PAGE_SIZE = 100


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
        "labels": ",".join(thread.get("labels", [])),
    }


def save_batch(emails: list, batch_num: int):
    """Save a batch of emails to JSON file."""
    filename = OUTPUT_DIR / f"emails_batch_{batch_num:04d}.json"
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(emails, f, indent=2, ensure_ascii=False)
    print(f"  Saved batch {batch_num}: {len(emails)} emails -> {filename.name}")


def merge_and_save_all():
    """Merge all batch files and create final CSV/JSON outputs."""
    all_emails = []

    # Find all batch files
    batch_files = sorted(OUTPUT_DIR.glob("emails_batch_*.json"))

    print(f"\nMerging {len(batch_files)} batch files...")
    for batch_file in batch_files:
        with open(batch_file, encoding='utf-8') as f:
            emails = json.load(f)
            all_emails.extend(emails)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # Save to JSON
    json_file = OUTPUT_DIR / f"hothawk_sent_emails_{timestamp}.json"
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump(all_emails, f, indent=2, ensure_ascii=False)

    # Save to CSV
    csv_file = OUTPUT_DIR / f"hothawk_sent_emails_{timestamp}.csv"
    if all_emails:
        with open(csv_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=all_emails[0].keys())
            writer.writeheader()
            writer.writerows(all_emails)

    # Clean up batch files
    for batch_file in batch_files:
        batch_file.unlink()

    return all_emails, csv_file, json_file


async def extract_emails_batch(browser_func, start_page: int, max_pages: int):
    """Extract emails using browser's evaluate function."""
    all_emails = []
    page_num = start_page
    batch_num = 1

    js_code = """
    async (pageNum, pageSize, workspaceId, apiBase) => {
        const url = `${apiBase}/threads?page=${pageNum}&take=${pageSize}&workspaceId=${workspaceId}&folder=SENT&isClient=false`;
        try {
            const res = await fetch(url, {
                credentials: 'include',
                headers: { 'Accept': 'application/json' }
            });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            return await res.json();
        } catch (e) {
            return { error: e.message };
        }
    }
    """

    while page_num < start_page + max_pages:
        try:
            result = await browser_func(js_code, page_num, PAGE_SIZE, WORKSPACE_ID, API_BASE)

            if result.get("error"):
                print(f"  Error on page {page_num}: {result['error']}")
                break

            data = result.get("data", [])
            if not data:
                print(f"  Page {page_num}: No more data")
                break

            emails = [flatten_email(thread) for thread in data]
            all_emails.extend(emails)

            print(f"  Page {page_num}: +{len(emails)} emails (total: {len(all_emails)})")

            # Save batch periodically
            if len(all_emails) >= 1000:
                save_batch(all_emails, batch_num)
                batch_num += 1
                all_emails = []

            page_num += 1
            await asyncio.sleep(0.05)

        except Exception as e:
            print(f"  Exception on page {page_num}: {e}")
            break

    # Save remaining emails
    if all_emails:
        save_batch(all_emails, batch_num)

    return page_num


async def main():
    """Main extraction workflow using external browser control."""
    print("=" * 60)
    print("HotHawk Sent Email Extractor (Browser-based)")
    print("=" * 60)
    print()
    print("To extract emails, run this script while the browser is")
    print("authenticated on https://app.hothawk.ai/mail/sent")
    print()
    print("Usage:")
    print("  1. Ensure you're logged into HotHawk in the browser")
    print("  2. Run: python extract_via_browser.py")
    print()
    print("This script expects to communicate with an existing")
    print("browser session via Playwright MCP.")
    print("=" * 60)

    print("\n\nStarting extraction...")
    print("Run the following JavaScript in your browser console:")
    print("-" * 60)
    print(open("extract.js").read())
    print("-" * 60)
    print("\nOr use the agent-browser CLI to execute the extract.js file")


if __name__ == "__main__":
    asyncio.run(main())
