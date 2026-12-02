"""
Makes backend/.env ready for running everything on this PC (start.bat).

- No .env yet: asks for the Neon connection string and writes the file,
  with a fresh secret key and encryption key.
- A .env that still points at a local database: offers to switch it to
  Neon (press Enter to keep the local one).
- Otherwise: changes nothing.

Run it with the backend's Python, which has the cryptography package.
"""

import secrets
import sys
from pathlib import Path
from urllib.parse import urlparse

from cryptography.fernet import Fernet

ENV_FILE = Path(__file__).resolve().parent.parent / "backend" / ".env"
PLACEHOLDER_KEY = "change-me-to-a-long-random-string"
LOCAL_HOSTS = {"localhost", "127.0.0.1", ""}

DEFAULTS = {
    "DJANGO_DEBUG": "True",
    "DJANGO_ALLOWED_HOSTS": "localhost,127.0.0.1",
    "DJANGO_CSRF_TRUSTED_ORIGINS": "http://localhost:3000",
    # Redis from docker compose (D-31): broker, cache and WebSocket layer.
    "REDIS_URL": "redis://localhost:6379/0",
}


def read_env() -> dict[str, str]:
    values = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def write_env(values: dict[str, str]) -> None:
    lines = ["# Written by scripts/setup_env.py for running on this PC. Never commit this file."]
    lines += [f"{key}={value}" for key, value in values.items()]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ask_database_url(allow_keep: bool) -> str:
    hint = " (or press Enter to keep the local database)" if allow_keep else ""
    while True:
        url = input(f"Paste your Neon connection string{hint}: ").strip().strip('"').strip("'")
        if not url and allow_keep:
            return ""
        if urlparse(url).scheme in ("postgres", "postgresql"):
            return url
        print("    That does not look right. It starts with postgresql:// (copy it from Neon > Connect).")


def main() -> int:
    is_new = not ENV_FILE.exists()
    values = {} if is_new else read_env()
    changed = is_new

    host = urlparse(values.get("DATABASE_URL", "")).hostname or ""
    if host in LOCAL_HOSTS:
        print("    The server needs a database. Use your Neon one (pooling off).")
        url = ask_database_url(allow_keep=not is_new and bool(values.get("DATABASE_URL")))
        if url:
            values["DATABASE_URL"] = url
            changed = True
            # A new database has no saved bot tokens yet, so a new key is safe.
            if not values.get("FIELD_ENCRYPTION_KEY"):
                values["FIELD_ENCRYPTION_KEY"] = Fernet.generate_key().decode()

    # Only with a new database: changing the key on an old one would make
    # its saved bot tokens unreadable and log everyone out.
    if changed and values.get("DJANGO_SECRET_KEY", PLACEHOLDER_KEY) == PLACEHOLDER_KEY:
        values["DJANGO_SECRET_KEY"] = secrets.token_urlsafe(50)
    for key, value in DEFAULTS.items():
        if key not in values:
            values[key] = value
            changed = True

    if changed:
        write_env(values)
        print(f"    Saved {ENV_FILE}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\n    Setup cancelled.")
        sys.exit(1)
