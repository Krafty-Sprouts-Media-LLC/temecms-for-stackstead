#!/usr/bin/env python3
"""Prints new values for the two secrets a site needs, to paste into Stackstead's Shared variables. It writes no file:
copy them from the screen, and keep TEME_APP_KEY somewhere safe, since it opens everything Teme encrypts.

  python3 scripts/make_secrets.py
"""

import base64
import secrets


def app_key() -> str:
    """Laravel's key: base64: and 32 random bytes."""
    return "base64:" + base64.b64encode(secrets.token_bytes(32)).decode()


def db_password() -> str:
    """64 hex digits: letters and digits only, so it is safe in any address or command."""
    return secrets.token_hex(32)


if __name__ == "__main__":
    print(f"TEME_APP_KEY={app_key()}")
    print(f"TEME_DB_PASSWORD={db_password()}")
