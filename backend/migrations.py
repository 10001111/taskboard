# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""Apply forward-only database updates before serving the affected requests."""
import threading

import config
import db

CHAT_MIGRATIONS = ("07_chat.sql", "08_chat_presence.sql", "10_chat_name_suffixes.sql", "11_member_chat.sql",
                   "13_chat_reset.sql")
ANNOUNCEMENT_MIGRATIONS = ("12_announcement_names.sql",)
COPY_MIGRATIONS = ("14_copy_sightings.sql",)
_lock = threading.Lock()
_chat_ready = False
_announcements_ready = False
_copies_ready = False


def _apply(names: tuple[str, ...]) -> None:
    with db.as_owner() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", [73490110])
        conn.execute(
            "CREATE TABLE IF NOT EXISTS public.taskboard_migrations "
            "(name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        conn.execute("REVOKE ALL ON public.taskboard_migrations FROM PUBLIC, anon, authenticated")
        applied = {row["name"] for row in conn.execute(
            "SELECT name FROM public.taskboard_migrations"
        ).fetchall()}
        for name in names:
            if name in applied:
                continue
            script = (config.ROOT / "database" / name).read_text(encoding="utf-8")
            conn.execute(script, prepare=False)
            conn.execute("INSERT INTO public.taskboard_migrations (name) VALUES (%s)", [name])


def ensure_chat_schema() -> None:
    global _chat_ready
    if _chat_ready:
        return
    with _lock:
        if _chat_ready:
            return
        _apply(CHAT_MIGRATIONS)
        _chat_ready = True


def ensure_announcement_schema() -> None:
    global _announcements_ready
    if _announcements_ready:
        return
    with _lock:
        if _announcements_ready:
            return
        _apply(ANNOUNCEMENT_MIGRATIONS)
        _announcements_ready = True


def ensure_copy_schema() -> None:
    global _copies_ready
    if _copies_ready:
        return
    with _lock:
        if _copies_ready:
            return
        _apply(COPY_MIGRATIONS)
        _copies_ready = True
