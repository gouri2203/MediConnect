import sys
import os

from config import BASE_DIR, load_dotenv
from email_service import get_smtp_credentials, send_test_email

def main():
    print("=" * 68)
    print(" MediConnect - Gmail SMTP Setup & Diagnostic Utility")
    print("=" * 68)

    # Ensure .env is fresh
    load_dotenv(override=True)
    email_user, email_pass, email_host, email_port = get_smtp_credentials()
    email_from = os.environ.get('EMAIL_FROM') or email_user

    print(f" EMAIL_HOST      : {email_host}")
    print(f" EMAIL_PORT      : {email_port} (587 TLS with automatic 465 SSL fallback)")
    print(f" EMAIL_USER      : {email_user if email_user else '[NOT CONFIGURED]'}")
    print(f" EMAIL_FROM      : {email_from if email_from else '[NOT CONFIGURED]'}")
    
    if not email_pass:
        masked_pw = "[NOT CONFIGURED]"
    elif len(email_pass) >= 4:
        masked_pw = "*" * (len(email_pass) - 4) + email_pass[-4:]
    else:
        masked_pw = "****"
    print(f" EMAIL_PASS      : {masked_pw} ({len(email_pass)} chars)")
    print("-" * 68)

    if not email_user or not email_pass:
        print("\n[!] EXACT ERROR: Gmail SMTP credentials are not configured in your .env file.")
        print("    Both EMAIL_USER and EMAIL_PASS must be provided.")
        print("\n--- Manual Steps to Setup Gmail App Password ---")
        print("1. Sign in to your Google Account (https://myaccount.google.com/).")
        print("2. Navigate to 'Security' -> '2-Step Verification' and turn it ON.")
        print("3. Navigate to 'App passwords' (https://myaccount.google.com/apppasswords).")
        print("4. Enter App Name: 'MediConnect' and click 'Create'.")
        print("5. Copy the 16-character generated password (e.g. 'abcd efgh ijkl mnop').")
        print("6. Open .env in the project root and fill in:")
        print("     EMAIL_HOST=smtp.gmail.com")
        print("     EMAIL_PORT=587")
        print("     EMAIL_USER=your_full_email@gmail.com")
        print("     EMAIL_PASS=abcdefghijklmnop   <-- 16 chars, NO spaces")
        print("     EMAIL_FROM=your_full_email@gmail.com")
        print("=" * 68)
        sys.exit(1)

    target_email = sys.argv[1].strip() if len(sys.argv) > 1 else email_user
    print(f"Attempting to send test verification email to: {target_email} ...")

    try:
        send_test_email(target_email)
        print("\n[✓] SUCCESS: Test email successfully sent!")
        print(f"    Delivered to: {target_email}")
        print("    Please check the inbox (or Spam/Junk folder if not in Inbox).")
        print("=" * 68)
        sys.exit(0)
    except Exception as err:
        print("\n[✕] EXACT ERROR: Email dispatch failed.")
        print(f"    Error: {err}")
        print("\n--- Troubleshooting Guide ---")
        print("  - 535 5.7.8 Username and Password not accepted:")
        print("    You must use a Google 'App Password' (16 characters, no spaces),")
        print("    NOT your regular Gmail account password. Also make sure 2FA is active.")
        print("    Create an App Password here: https://myaccount.google.com/apppasswords")
        print("  - Connection Refused or Timeout:")
        print("    The mailer automatically retried port 587 (TLS) and port 465 (SSL).")
        print("    Check your network connection and ensure your firewall allows outbound SMTP.")
        print("=" * 68)
        sys.exit(1)

if __name__ == '__main__':
    main()
