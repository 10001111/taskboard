# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""The practice accounts' chat rooms (database/07_chat.sql).

Alice and Bob are shared: many visitors can be signed in as Alice at the same moment. Each practice account has one
room, and everyone signed in to that account shares it, so strangers using the same account can talk to each other.
The room IS the account: a message belongs to the account's user_id, and Row Level Security lets an account see
only its own room's messages. Accounts people make for themselves have no chat, because a room of one is a diary.

Everyone in a room is the same account, so who wrote a message can't come from the account. Two things stand in:
* a nickname the visitor picks (checked like a message), shown next to each message, and
* a random sender id kept in the visitor's signed cookie, so the page can show "your" messages on the right.
  Only "mine: true/false" ever leaves the server; nobody sees anyone else's sender id.

The chat is public (anyone who reads the sign-in card can join), so it protects itself: short messages, one message
every few seconds per visitor, no links, no common swear words or slurs, and only the latest messages are kept.
"""
import secrets
import time
import unicodedata

import db
import moderation
import profiles

MAX_BODY = 300
MAX_NICKNAME = 24
KEEP = 100                # messages kept per room; older ones are deleted
SECONDS_BETWEEN = 3       # per visitor
ROOM_BURST = (8, 10)      # at most 8 messages per room in any 10 seconds, whoever sends them
OFFLINE_SECONDS = 90
AFK_SECONDS = 300
OFFLINE_KEEP_SECONDS = 900
PRESENCE_LOCK = 867530912


def room(user_id: str) -> str:
    """The room's name ("alice" or "bob"), or NotAllowed for any other account."""
    name = profiles._practice(user_id)
    if not name:
        raise profiles.NotAllowed("The chat is for the shared practice accounts (Alice and Bob), where several people "
                                  "use one account at once. Your own account is yours alone, so it has no chat.")
    return name


def new_sender() -> str:
    """A random id for one visitor's browser, kept in their signed cookie."""
    return secrets.token_hex(8)


MAX_LINES = 6


def _clean(text, limit: int, what: str) -> str:
    """Tidy the spaces, keep a message's line breaks (Shift+Enter in the prompt bar), then check it."""
    lines = [" ".join(line.split()) for line in text.splitlines()] if isinstance(text, str) else []
    if what == "nickname":
        lines = [" ".join(lines)]
    text = "\n".join(line for line in lines if line)
    if text.count("\n") >= MAX_LINES:
        raise ValueError(f"A {what} has at most {MAX_LINES} lines: keep it short, so the room stays readable.")
    if not text:
        raise ValueError(f"Write a {what} first.")
    if len(text) > limit:
        raise ValueError(f"A {what} is at most {limit} characters: short messages keep a busy room readable.")
    moderation.check(text, what)
    return text


def messages(user_id: str, sender: str | None, after: int = 0) -> dict:
    """The room's messages newer than id `after` (all kept ones when after is 0), oldest first."""
    name = room(user_id)
    with db.as_role("authenticated", user_id) as conn:
        rows = conn.execute(
            "SELECT id, nickname, body, created_at, sender FROM public.chat_messages WHERE id > %s "
            "ORDER BY id DESC LIMIT %s", [after, KEEP]
        ).fetchall()
    return {
        "room": name,
        "messages": [{"id": r["id"], "nickname": r["nickname"], "body": r["body"],
                      "created_at": r["created_at"].isoformat(), "mine": bool(sender) and r["sender"] == sender}
                     for r in reversed(rows)],
    }


def _nickname_key(nickname: str) -> str:
    return unicodedata.normalize("NFKC", nickname).casefold()


def _refresh_presence(conn, sender: str, nickname, idle_seconds: int) -> dict:
    """Reserve a unique name and refresh presence while holding the cross-room transaction lock."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", [PRESENCE_LOCK])
    conn.execute(
        "DELETE FROM public.chat_presence WHERE last_seen < now() - make_interval(secs => %s)",
        [OFFLINE_SECONDS + OFFLINE_KEEP_SECONDS],
    )
    existing = conn.execute(
        "SELECT nickname, last_seen > now() - make_interval(secs => %s) AS connected "
        "FROM public.chat_presence WHERE sender = %s", [OFFLINE_SECONDS, sender],
    ).fetchone()
    try:
        chosen = _clean(nickname, MAX_NICKNAME, "nickname") if nickname is not None and nickname != "" else ""
        error = ""
    except ValueError as exc:
        chosen, error = "", str(exc)
    key = _nickname_key(chosen)
    available = conn.execute("SELECT * FROM public.chat_name_availability(%s, %s)", [key, sender]).fetchone()
    count = available["connected_count"] + (0 if existing and existing["connected"] else 1)
    minimum = min(MAX_NICKNAME, 4 + (max(count, 1) - 1) // 50)
    if chosen and len(chosen) < minimum:
        error = f"Your nickname needs at least {minimum} characters for {count} connected visitors."
    elif chosen and available["taken"]:
        error = "That nickname is already in use. Choose a different one."
    if error or not chosen:
        chosen = existing["nickname"] if existing and len(existing["nickname"]) >= minimum else ""
        while not chosen:
            candidate = "Guest" + str(secrets.randbelow(10**19)).zfill(19)
            taken = conn.execute("SELECT taken FROM public.chat_name_availability(%s, %s)",
                                 [_nickname_key(candidate), sender]).fetchone()["taken"]
            if not taken:
                chosen = candidate
        key = _nickname_key(chosen)
    conn.execute(
        "INSERT INTO public.chat_presence (sender, nickname, nickname_key, last_seen, last_active) "
        "VALUES (%s, %s, %s, now(), now() - make_interval(secs => %s)) "
        "ON CONFLICT (user_id, sender) DO UPDATE SET nickname = EXCLUDED.nickname, "
        "nickname_key = EXCLUDED.nickname_key, last_seen = EXCLUDED.last_seen, last_active = EXCLUDED.last_active",
        [sender, chosen, key, idle_seconds],
    )
    return {"nickname": chosen, "nickname_error": error, "min_nickname_length": minimum}


def presence(user_id: str, sender: str, nickname, idle_seconds) -> dict:
    """Refresh this browser's presence and return the room's visitors, without exposing sender ids."""
    room(user_id)
    if not isinstance(idle_seconds, int) or isinstance(idle_seconds, bool) or not 0 <= idle_seconds <= 86400:
        raise ValueError("idle_seconds must be a whole number from 0 to 86400.")
    with db.as_role("authenticated", user_id) as conn:
        name_info = _refresh_presence(conn, sender, nickname, idle_seconds)
        rows = conn.execute(
            "SELECT sender, nickname, CASE "
            "WHEN last_seen <= now() - make_interval(secs => %s) THEN 'offline' "
            "WHEN last_active <= now() - make_interval(secs => %s) THEN 'afk' "
            "ELSE 'online' END AS status FROM public.chat_presence ORDER BY nickname, sender",
            [OFFLINE_SECONDS, AFK_SECONDS],
        ).fetchall()
    return {
        **name_info,
        "online_count": sum(row["status"] != "offline" for row in rows),
        "visitors": [{"nickname": row["nickname"], "status": row["status"], "mine": row["sender"] == sender}
                     for row in rows],
    }


def post(user_id: str, sender: str, nickname, body, last_sent: float | None) -> dict:
    """Add a message to the account's room. `last_sent` is when this visitor last sent one (from their cookie)."""
    room(user_id)
    nickname = _clean(nickname, MAX_NICKNAME, "nickname")
    body = _clean(body, MAX_BODY, "message")
    if last_sent and time.time() - last_sent < SECONDS_BETWEEN:
        raise ValueError(f"One message every {SECONDS_BETWEEN} seconds, please: give others a chance to answer.")
    burst, seconds = ROOM_BURST
    with db.as_role("authenticated", user_id) as conn:
        name_info = _refresh_presence(conn, sender, nickname, 0)
        if name_info["nickname_error"]:
            raise ValueError(name_info["nickname_error"])
        nickname = name_info["nickname"]
        recent = conn.execute(
            "SELECT count(*) AS n FROM public.chat_messages WHERE created_at > now() - make_interval(secs => %s)",
            [seconds],
        ).fetchone()["n"]
        if recent >= burst:
            raise ValueError("The room is very busy right now. Wait a few seconds and try again.")
        row = conn.execute(
            "INSERT INTO public.chat_messages (nickname, body, sender) VALUES (%s, %s, %s) "
            "RETURNING id, nickname, body, created_at",
            [nickname, body, sender],
        ).fetchone()
        # Keep only the latest messages: a chat is a conversation, not an archive.
        conn.execute(
            "DELETE FROM public.chat_messages WHERE id IN "
            "(SELECT id FROM public.chat_messages ORDER BY id DESC OFFSET %s)", [KEEP]
        )
    return {"id": row["id"], "nickname": row["nickname"], "body": row["body"],
            "created_at": row["created_at"].isoformat(), "mine": True}
