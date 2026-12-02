# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""Settings for the backend, read from the .env file next to README.md.

Keeping settings in .env (and out of the code) means the code can be shared without sharing passwords.
.env is listed in .gitignore, so git never picks it up. .env.example shows what goes in it.
"""
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent  # the example-website folder
load_dotenv(ROOT / ".env")


def online() -> bool:
    """True on the public website (TASKBOARD_ONLINE=1, set in Vercel). Read on every call, so tests can switch it.

    Online, the practice accounts' name, email and password are locked, the slow-query testing tool is off, the
    session cookie is sent over HTTPS only, and new accounts stop at MAX_ACCOUNTS."""
    return os.environ.get("TASKBOARD_ONLINE", "").strip().lower() in ("1", "true", "yes")


class SettingsError(RuntimeError):
    """A setting is missing or still holds a placeholder."""


@dataclass(frozen=True)
class Settings:
    database_url: str
    secret_key: str
    redis_url: str | None
    port: int
    max_accounts: int | None  # None: no limit


def load() -> Settings:
    # Vercel's Neon integration sets both. The unpooled (direct) address keeps SET LOCAL ROLE, set_config and the
    # statement_timeout start-up option working exactly as on your own computer.
    database_url = (os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL", "")).strip()
    if not database_url:
        raise SettingsError("DATABASE_URL is missing. Copy .env.example to .env and follow the steps in README.md.")
    if "YOUR_PASSWORD" in database_url:
        raise SettingsError("DATABASE_URL still says YOUR_PASSWORD. Put the database user's real password in .env.")

    secret_key = os.environ.get("SECRET_KEY", "").strip()
    if len(secret_key) < 32 or secret_key.startswith("change-me"):
        raise SettingsError(
            "SECRET_KEY must be a long random value. Make one with:\n"
            "  python -c \"import secrets; print(secrets.token_hex(32))\"\n"
            "and paste it into .env."
        )

    return Settings(
        database_url=database_url,
        secret_key=secret_key,
        redis_url=os.environ.get("REDIS_URL", "").strip() or None,
        port=int(os.environ.get("PORT", "5000")),
        max_accounts=int(os.environ.get("MAX_ACCOUNTS") or (500 if online() else 0)) or None,
    )
