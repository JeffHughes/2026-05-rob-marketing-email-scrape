#!/usr/bin/env python3
"""
Extract all sent emails from HotHawk using Playwright's browser context.
Uses the existing authenticated browser session to make API calls.
"""
import asyncio
import json
import csv
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright

# API Configuration
WORKSPACE_ID = "0e57d4e1-412b-4c4d-8796-042fb43affbe"
API_BASE = "https://api.hothawk.ai"
PAGE_SIZE = 100

OUTPUT_DIR = Path(__file__).parent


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


async def extract_all_emails():
    """Extract all emails using browser's context (CDP connection)."""
    all_emails = []

    async with async_playwright() as p:
        # Connect to the existing browser via CDP
        # The browser is already running with the user's session
        browser = await p.chromium.connect_over_cdp("http://localhost:9222")
        context = browser.contexts[0] if browser.contexts else await browser.new_context()
        page = await context.new_page()

        print("Connected to browser via CDP")

        # Navigate to trigger auth
        await page.goto("https://app.hothawk.ai/mail/sent", wait_until="networkidle")
        print(f"Loaded page: {page.url}")

        # Get all cookies including cross-domain ones
        cookies = await context.cookies()
        print(f"Found {len(cookies)} cookies")

        # Use page.evaluate to make API calls with browser's native fetch
        # This uses the browser's cookies automatically
        js_extraction = """
        async () => {
            const WORKSPACE_ID = "0e57d4e1-412b-4c4d-8796-042fb43affbe";
            const API_BASE = "https://api.hothawk.ai";
            const PAGE_SIZE = 100;
            const MAX_PAGES = 50;  // Test with 5000 emails first

            const allEmails = [];
            let page = 1;
            let hasMore = true;

            console.log("Starting extraction via browser fetch...");

            while (hasMore && page <= MAX_PAGES) {
                const url = `${API_BASE}/threads?page=${page}&take=${PAGE_SIZE}&workspaceId=${WORKSPACE_ID}&folder=SENT&isClient=false`;

                try {
                    // Use native fetch - browser handles cookies automatically
                    const res = await fetch(url);

                    if (!res.ok) {
                        console.error(`HTTP ${res.status} on page ${page}`);
                        if (res.status === 401) {
                            return { error: "Authentication failed", status: 401 };
                        }
                        hasMore = false;
                        break;
                    }

                    const data = await res.json();

                    if (!data.data || data.data.length === 0) {
                        hasMore = false;
                        break;
                    }

                    // Flatten immediately
                    for (const thread of data.data) {
                        const to = thread.to?.[0] || {};
                        allEmails.push({
                            id: thread.id,
                            thread_id: thread.threadId,
                            from_name: thread.fromName,
                            from_email: thread.fromEmail,
                            to_name: to.name || '',
                            to_email: to.address || '',
                            subject: thread.subject,
                            sent_date: thread.lastSentDate || thread.date,
                            created_at: thread.createdAt,
                            account_id: thread.accountId,
                            contact_id: thread.contactId || '',
                            sequence_id: thread.sequenceId || '',
                            is_done: thread.isDone,
                            has_draft: thread.hasDraft,
                            labels: (thread.labels || []).join(','),
                        });
                    }

                    if (page % 10 === 0 || page === 1) {
                        console.log(`Page ${page}: ${allEmails.length} emails`);
                    }

                    page++;
                    await new Promise(r => setTimeout(r, 100));
                } catch (e) {
                    console.error(`Error on page ${page}:`, e.message);
                    hasMore = false;
                }
            }

            window.__extractedEmails = allEmails;
            return {
                count: allEmails.length,
                message: hasMore ? "Limited extraction" : "Complete extraction"
            };
        }
        """

        try:
            result = await page.evaluate(js_extraction)

            if result.get("error"):
                print(f"ERROR: {result['error']} (status: {result.get('status')})")
                return []

            print(f"Extraction result: {result}")

            # Get the data from window
            emails = await page.evaluate("() => window.__extractedEmails || []")
            all_emails = emails

        except Exception as e:
            print(f"Extraction failed: {e}")
            return []

        await browser.close()

    return all_emails


def save_to_csv(emails: list, filename: str = None):
    """Save emails to CSV format."""
    if not filename:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = OUTPUT_DIR / f"hothawk_sent_emails_{timestamp}.csv"

    if not emails:
        print("No emails to save")
        return None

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
    print("HotHawk Sent Email Extractor (Playwright CDP)")
    print("=" * 60)
    print("Connecting to existing browser session...")
    print("=" * 60)

    try:
        emails = await extract_all_emails()
    except Exception as e:
        print(f"\nConnection failed: {e}")
        print("Make sure the browser is running with remote debugging enabled.")
        return

    if not emails:
        print("\nNo emails extracted!")
        return

    print(f"\nExtraction complete: {len(emails)} emails")

    # Save in multiple formats
    csv_file = save_to_csv(emails)
    json_file = save_to_json(emails)

    print("\n" + "=" * 60)
    print("Export Summary:")
    if csv_file:
        print(f"  CSV: {csv_file}")
    if json_file:
        print(f"  JSON: {json_file}")
    print(f"  Total emails: {len(emails)}")
    print("=" * 60)

    # Show sample
    print("\nSample records:")
    for email in emails[:5]:
        print(f"  - {email['to_name']} <{email['to_email']}>: {email['subject'][:40]}...")


if __name__ == "__main__":
    asyncio.run(main())
