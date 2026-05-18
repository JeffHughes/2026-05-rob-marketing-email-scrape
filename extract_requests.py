#!/usr/bin/env python3
"""
Extract all sent emails from HotHawk using requests library.
Uses cookies from browser session for authentication.
"""
import requests
import json
import csv
import time
from datetime import datetime
from pathlib import Path

# API Configuration
WORKSPACE_ID = "0e57d4e1-412b-4c4d-8796-042fb43affbe"
API_BASE = "https://api.hothawk.ai"
PAGE_SIZE = 100

OUTPUT_DIR = Path(__file__).parent

# JWT Token (from browser localStorage)
JWT_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJlODkzNjVkNC1lMTQwLTQyYzctYjM2Yi01ODRkMTUwODkwMTciLCJlbWFpbCI6InJvYkBhZHZhbmNlZHJlY3J1aXRpbmdzb2x1dGlvbnMuY29tIiwiZnVsbE5hbWUiOiJSb2IgTG93ZSIsInRlYW1JZCI6ImQ0ZTBkNDZhLTg4NzMtNDM5Yi05YTQ1LWJjYjZlYjkyNjZiMyIsInJvbGVzIjpbIlRFQU1fTUVNQkVSIl0sImlhdCI6MTc3OTEzOTI5NywiZXhwIjoxNzc5NzQ0MDk3fQ.clJVL5heVH7wNs9Btq0uwcu2imQZMCD7TDCWUEJRRSI"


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
        "labels": ",".join([l.get('name', str(l)) if isinstance(l, dict) else str(l) for l in thread.get("labels", [])]),
        "warmup_tag_id": thread.get("warmupTagId", ""),
    }


def fetch_page(session: requests.Session, page: int) -> list:
    """Fetch a single page of emails."""
    url = (
        f"{API_BASE}/threads"
        f"?page={page}"
        f"&take={PAGE_SIZE}"
        f"&workspaceId={WORKSPACE_ID}"
        f"&folder=SENT"
        f"&isClient=false"
    )

    try:
        resp = session.get(url, timeout=30)
        if resp.status_code == 401:
            print(f"ERROR: Token expired or invalid (401)")
            return None
        if resp.status_code != 200:
            print(f"ERROR: HTTP {resp.status_code} on page {page}")
            print(f"Response: {resp.text[:200]}")
            return []

        data = resp.json()
        return data.get("data", [])
    except Exception as e:
        print(f"ERROR on page {page}: {e}")
        return []


def extract_all_emails():
    """Extract all emails with progress tracking."""
    all_emails = []

    # Create session with proper headers and cookies
    session = requests.Session()

    # Set default headers
    session.headers.update({
        "Authorization": f"Bearer {JWT_TOKEN}",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://app.hothawk.ai/",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36",
        "Origin": "https://app.hothawk.ai",
    })

    # Load cookies from file
    try:
        with open(OUTPUT_DIR / "cookies.json") as f:
            cookie_list = json.load(f)
        for c in cookie_list:
            session.cookies.set(c['name'], c['value'], domain=c.get('domain', '.hothawk.ai'))
        print(f"Loaded {len(cookie_list)} cookies")
    except Exception as e:
        print(f"Warning: Could not load cookies: {e}")

    # First, get the total count
    print("Fetching first page to determine total...")

    first_page = fetch_page(session, 1)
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
        data = fetch_page(session, page)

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
        time.sleep(0.05)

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


def main():
    """Main extraction workflow."""
    print("=" * 60)
    print("HotHawk Sent Email Extractor (requests)")
    print("=" * 60)
    print(f"Workspace ID: {WORKSPACE_ID}")
    print(f"Expected emails: ~73,872")
    print("=" * 60)

    # Extract emails
    emails = extract_all_emails()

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
    main()
