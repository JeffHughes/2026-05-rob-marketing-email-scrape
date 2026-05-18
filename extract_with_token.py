#!/usr/bin/env python3
"""
Extract all sent emails from HotHawk using the JWT token.
Fetches all 73,872 emails via the API with proper authentication.
"""
import asyncio
import aiohttp
import json
import csv
from datetime import datetime
from pathlib import Path

# API Configuration
WORKSPACE_ID = "0e57d4e1-412b-4c4d-8796-042fb43affbe"
API_BASE = "https://api.hothawk.ai"
PAGE_SIZE = 100

# JWT Token (from browser localStorage)
# NOTE: This token expires - you may need to refresh it from the browser
JWT_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlODkzNjVkNC1lMTQwLTQyYzctYjM2Yi01ODRkMTUwODkwMTciLCJlbWFpbCI6InJvYkBhZHZhbmNlZHJlY3J1dGluZ3NvbHV0aW9ucy5jb20iLCJmdWxsTmFtZSI6IlJvYiBMb3dlIiwidGVhbUlkIjoiZDRlMGQ0NmEtODg3My00MzliLTlhNDUtYmNiNmViOTI2NmIzIiwicm9sZXMiOlsiVEVBTV9NRU1CRVIiXSwiaWF0IjoxNzc5MTM5Mjk3LCJleHAiOjE3Nzk3NDQwOTd9.clJVL5heVH7wNs9Btq0uwcu2imQZMCD7TDCWUEJRRSI"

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


async def fetch_page(session: aiohttp.ClientSession, page: int) -> list:
    """Fetch a single page of emails."""
    url = (
        f"{API_BASE}/threads"
        f"?page={page}"
        f"&take={PAGE_SIZE}"
        f"&workspaceId={WORKSPACE_ID}"
        f"&folder=SENT"
        f"&isClient=false"
    )

    headers = {
        "Authorization": f"Bearer {JWT_TOKEN}",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://app.hothawk.ai/",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
        "Origin": "https://app.hothawk.ai",
    }

    # Load cookies from file into session before request
    try:
        with open(OUTPUT_DIR / "cookies.json") as f:
            cookie_list = json.load(f)
        for c in cookie_list:
            session.cookie_jar.update_cookies({c['name']: c['value']})
    except Exception as e:
        pass  # Cookies not critical if we have auth token

    try:
        async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
            if resp.status == 401:
                print(f"ERROR: Token expired or invalid (401)")
                return None
            if resp.status != 200:
                print(f"ERROR: HTTP {resp.status} on page {page}")
                return []

            data = await resp.json()
            return data.get("data", [])
    except Exception as e:
        print(f"ERROR on page {page}: {e}")
        return []


async def extract_all_emails():
    """Extract all emails with progress tracking."""
    all_emails = []

    # First, get the total count
    print("Fetching first page to determine total...")

    async with aiohttp.ClientSession() as session:
        first_page = await fetch_page(session, 1)
        if first_page is None:
            print("Authentication failed. Token may be expired.")
            return []

        if not first_page:
            print("No emails found or error occurred.")
            return []

        all_emails.extend([flatten_email(t) for t in first_page])
        print(f"Page 1: {len(all_emails)} emails collected")

        # Estimate total pages (we know there are ~73,872)
        estimated_pages = 740
        print(f"Estimated {estimated_pages} pages to fetch...")

        # Fetch remaining pages
        for page in range(2, estimated_pages + 1):
            data = await fetch_page(session, page)

            if data is None:
                print("Stopping: Authentication error")
                break

            if not data:
                print(f"Page {page}: No more data, stopping.")
                break

            all_emails.extend([flatten_email(t) for t in data])

            if page % 10 == 0:
                print(f"Page {page}: {len(all_emails)} emails collected")

            # Rate limiting
            await asyncio.sleep(0.05)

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
    print("HotHawk Sent Email Extractor")
    print("=" * 60)
    print(f"Workspace ID: {WORKSPACE_ID}")
    print(f"Expected emails: ~73,872")
    print("=" * 60)

    # Check if aiohttp is available
    try:
        import aiohttp
    except ImportError:
        print("\nInstalling aiohttp...")
        import subprocess
        subprocess.run(["pip", "install", "aiohttp"], check=True)
        import aiohttp

    # Extract emails
    emails = await extract_all_emails()

    if not emails:
        print("\nNo emails extracted!")
        print("The JWT token may have expired. Please refresh it from the browser.")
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
