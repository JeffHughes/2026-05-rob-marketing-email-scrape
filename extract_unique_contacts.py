#!/usr/bin/env python3
"""
Extract unique email addresses and names from the extracted emails.
Creates a simple CSV with just name and email for CRM import.
"""
import csv
from pathlib import Path
from collections import OrderedDict

OUTPUT_DIR = Path(__file__).parent
INPUT_FILE = OUTPUT_DIR / "hothawk_sent_emails_20260518_164249.csv"
OUTPUT_FILE = OUTPUT_DIR / "unique_contacts.csv"


def extract_unique_contacts():
    """Extract unique contacts from the email data."""
    contacts = OrderedDict()  # Preserve order, remove duplicates

    print("Reading email data...")

    with open(INPUT_FILE, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)

        for row in reader:
            email = row.get('to_email', '').strip()
            name = row.get('to_name', '').strip()

            if email:  # Only add if email exists
                # Keep the first name we encounter for each email
                if email not in contacts:
                    contacts[email] = name

    print(f"Found {len(contacts)} unique contacts")

    # Write to CSV
    with open(OUTPUT_FILE, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(['name', 'email'])  # Header

        for email, name in contacts.items():
            writer.writerow([name, email])

    print(f"Saved to {OUTPUT_FILE}")
    print(f"  Total unique contacts: {len(contacts)}")

    # Show first 10 samples
    print("\nSample contacts:")
    for i, (email, name) in enumerate(list(contacts.items())[:10]):
        print(f"  - {name or '(no name)'} <{email}>")

    return len(contacts)


if __name__ == "__main__":
    extract_unique_contacts()
