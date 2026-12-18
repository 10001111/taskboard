# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""Chat rooms for practice and registered accounts (database/11_member_chat.sql).

Alice and Bob are shared: many visitors can be signed in as Alice at the same moment. Each practice account has one
room, and everyone signed in to that account shares it, so strangers using the same account can talk to each other.
Registered accounts share a members' room. Row Level Security keeps it separate from the two practice rooms.

Everyone in a room is the same account, so who wrote a message can't come from the account. Two things stand in:
* a nickname the visitor picks (checked like a message), shown next to each message, and
* a random sender id kept in the visitor's signed cookie, so the page can show "your" messages on the right.
  Only "mine: true/false" ever leaves the server; nobody sees anyone else's sender id.

The chat is public (anyone who reads the sign-in card can join), so it protects itself: short messages, one message
every few seconds per visitor, no links, no common swear words or slurs, and only the latest messages are kept.

Registered accounts may reset the members' room: every message goes, for everyone (database/13_chat_reset.sql).
The practice rooms can't be reset, because anyone at all can be Alice or Bob.
"""
import secrets
import string
import time

import db
import migrations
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
SUFFIX_ALPHABET = string.ascii_lowercase + string.digits


def room(user_id: str) -> str:
    """The practice account's room, or the shared room for registered accounts."""
    name = profiles._practice(user_id) or "members"
    migrations.ensure_chat_schema()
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


def _suffix(conn, sender: str) -> str:
    """Reserve a stable suffix, retrying prefix collisions without exposing the sender id."""
    row = conn.execute("SELECT suffix FROM public.chat_identities WHERE sender = %s", [sender]).fetchone()
    if row:
        return row["suffix"]
    for _ in range(32):
        suffix = "".join(secrets.choice(SUFFIX_ALPHABET) for _ in range(6))
        row = conn.execute(
            "INSERT INTO public.chat_identities (sender, suffix) VALUES (%s, %s) "
            "ON CONFLICT DO NOTHING RETURNING suffix", [sender, suffix],
        ).fetchone()
        if row:
            return row["suffix"]
        row = conn.execute("SELECT suffix FROM public.chat_identities WHERE sender = %s", [sender]).fetchone()
        if row:
            return row["suffix"]
    raise ValueError("Could not assign a chat name right now. Please try again.")


def _suffix_length(online_count: int) -> int:
    return 6 if online_count >= 50 else 4


def _online_count(conn) -> int:
    return conn.execute(
        "SELECT count(*) AS n FROM public.chat_presence WHERE last_seen > now() - make_interval(secs => %s)",
        [OFFLINE_SECONDS],
    ).fetchone()["n"]


def messages(user_id: str, sender: str | None, after: int = 0) -> dict:
    """The room's messages newer than id `after` (all kept ones when after is 0), oldest first."""
    name = room(user_id)
    with db.as_role("authenticated", user_id) as conn:
        rows = conn.execute(
            "SELECT m.id, m.nickname, m.body, m.created_at, m.sender, i.suffix "
            "FROM public.chat_messages m LEFT JOIN public.chat_identities i "
            "ON i.user_id = m.user_id AND i.sender = m.sender WHERE m.id > %s "
            "ORDER BY m.id DESC LIMIT %s", [after, KEEP]
        ).fetchall()
        length = _suffix_length(_online_count(conn))
        for row in rows:
            if row["suffix"] is None:
                row["suffix"] = _suffix(conn, row["sender"])
        reset = conn.execute("SELECT reset_at FROM public.chat_resets").fetchone()  # RLS: this room's only
    return {
        "room": name,
        "suffix_length": length,
        # When the room was last emptied: a page that sees it change clears its list.
        "reset_at": reset["reset_at"].isoformat() if reset else None,
        "messages": [{"id": r["id"], "nickname": r["nickname"] + r["suffix"][:length], "body": r["body"],
                      "created_at": r["created_at"].isoformat(), "mine": bool(sender) and r["sender"] == sender}
                     for r in reversed(rows)],
    }


def presence(user_id: str, sender: str, nickname, idle_seconds) -> dict:
    """Refresh this browser's presence and return the room's visitors, without exposing sender ids."""
    room(user_id)
    if not isinstance(idle_seconds, int) or isinstance(idle_seconds, bool) or not 0 <= idle_seconds <= 86400:
        raise ValueError("idle_seconds must be a whole number from 0 to 86400.")
    if nickname is None or (isinstance(nickname, str) and not nickname.strip()):
        nickname = "Visitor"
    else:
        nickname = _clean(nickname, MAX_NICKNAME, "nickname")
    with db.as_role("authenticated", user_id) as conn:
        _suffix(conn, sender)
        conn.execute(
            "DELETE FROM public.chat_presence WHERE last_seen < now() - make_interval(secs => %s)",
            [OFFLINE_SECONDS + OFFLINE_KEEP_SECONDS],
        )
        conn.execute(
            "INSERT INTO public.chat_presence (sender, nickname, last_seen, last_active) "
            "VALUES (%s, %s, now(), now() - make_interval(secs => %s)) "
            "ON CONFLICT (user_id, sender) DO UPDATE SET nickname = EXCLUDED.nickname, "
            "last_seen = EXCLUDED.last_seen, last_active = EXCLUDED.last_active",
            [sender, nickname, idle_seconds],
        )
        rows = conn.execute(
            "SELECT p.sender, p.nickname, i.suffix, CASE "
            "WHEN p.last_seen <= now() - make_interval(secs => %s) THEN 'offline' "
            "WHEN p.last_active <= now() - make_interval(secs => %s) THEN 'afk' "
            "ELSE 'online' END AS status FROM public.chat_presence p LEFT JOIN public.chat_identities i "
            "ON i.user_id = p.user_id AND i.sender = p.sender ORDER BY p.nickname, p.sender",
            [OFFLINE_SECONDS, AFK_SECONDS],
        ).fetchall()
        online_count = sum(row["status"] != "offline" for row in rows)
        length = _suffix_length(online_count)
        for row in rows:
            if row["suffix"] is None:
                row["suffix"] = _suffix(conn, row["sender"])
    return {
        "online_count": online_count,
        "suffix_length": length,
        "visitors": [{"nickname": row["nickname"] + row["suffix"][:length],
                      "status": row["status"], "mine": row["sender"] == sender}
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
        recent = conn.execute(
            "SELECT count(*) AS n FROM public.chat_messages WHERE created_at > now() - make_interval(secs => %s)",
            [seconds],
        ).fetchone()["n"]
        if recent >= burst:
            raise ValueError("The room is very busy right now. Wait a few seconds and try again.")
        suffix = _suffix(conn, sender)
        length = _suffix_length(_online_count(conn))
        row = conn.execute(
            "INSERT INTO public.chat_messages (nickname, body, sender) VALUES (%s, %s, %s) "
            "RETURNING id, nickname, body, created_at",
            [nickname, body, sender],
        ).fetchone()
        # Keep only the latest messages: a chat is a conversation, not an archive.
        conn.execute("SELECT public.chat_trim_messages()")
    return {"id": row["id"], "nickname": row["nickname"] + suffix[:length], "body": row["body"],
            "created_at": row["created_at"].isoformat(), "mine": True}


def reset(user_id: str) -> dict:
    """Delete every message in the members' room, for everyone in it. Registered accounts only."""
    if room(user_id) != "members":
        raise profiles.NotAllowed("Only registered accounts can reset a chat room. Alice's and Bob's practice rooms "
                                  "can't be reset, because anyone can sign in to them.")
    with db.as_role("authenticated", user_id) as conn:
        removed = conn.execute("SELECT public.chat_reset_room() AS n").fetchone()["n"]
        reset_at = conn.execute("SELECT reset_at FROM public.chat_resets").fetchone()["reset_at"]
    return {"room": "members", "removed": removed, "reset_at": reset_at.isoformat()}
