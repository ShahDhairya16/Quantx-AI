"""Create an account, set its password, or disable it.

From the backend folder:
  python -m app.users you@example.com --name "Your Name"
  python -m app.users you@example.com --disable
The password is asked for and never shown.
"""

from __future__ import annotations

import argparse
import getpass
import sys

from app.db import DatabaseError, transaction
from app.security import MIN_PASSWORD_LENGTH, hash_password


def save_user(email: str, password: str, name: str | None = None) -> None:
    email = email.strip().casefold()
    if "@" not in email or len(email) > 255:
        raise ValueError("Enter a valid email address.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Use at least {MIN_PASSWORD_LENGTH} characters.")
    with transaction() as cursor:
        cursor.execute(
            "INSERT INTO app_users (email, password_hash, display_name, role, is_active) VALUES (%s, %s, %s, 'USER', 1)"
            " ON DUPLICATE KEY UPDATE password_hash = VALUES(password_hash), is_active = 1,"
            " display_name = COALESCE(%s, display_name)",
            (email, hash_password(password), (name or email.split("@")[0])[:120], name[:120] if name else None),
        )


def disable_user(email: str) -> bool:
    with transaction() as cursor:
        return cursor.execute("UPDATE app_users SET is_active = 0 WHERE email = %s", (email.strip().casefold(),)) > 0


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.users", description="Create, update or disable a QuantX AI account.")
    parser.add_argument("email")
    parser.add_argument("--name", help="display name")
    parser.add_argument("--disable", action="store_true", help="block this account")
    options = parser.parse_args()
    try:
        if options.disable:
            print("Account disabled." if disable_user(options.email) else "No active account with that email.")
            return
        password = getpass.getpass("New password: ")
        if password != getpass.getpass("Repeat it: "):
            sys.exit("The passwords do not match.")
        save_user(options.email, password, options.name)
        print("Account saved.")
    except (ValueError, DatabaseError) as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
