# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""The service layer for profiles: a name, a picture and the sign-in email (database/05_profiles.sql).

Name and picture live in public.profiles and go through db.as_role("authenticated"), so Row Level Security keeps
each user to their own row, like lists and tasks. The email lives in auth.users, which only the owner may change:
that goes through db.as_owner(), and only after the user's password checks out, so someone who finds a signed-in
browser can't take over the account by changing its email.
"""
import psycopg

import auth
import config
import db
import moderation


class NotAllowed(Exception):
    """A change the website refuses for this account (answered with 403)."""


# The drawn pictures in frontend/avatars/<name>.svg (database/06_avatar_presets.sql has the same list).
PRESETS = ("fox", "owl", "cat", "whale", "robot", "cactus", "planet", "rocket")

MAX_NAME = 60
MAX_AVATAR = 512 * 1024  # bytes; the table has the same CHECK

# What a picture's first bytes must be for each type the website accepts. SVG is left out on purpose: it can carry
# scripts. Checking the bytes, not only the Content-Type the browser sent, stops a file pretending to be an image.
SIGNATURES = {
    "image/png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": lambda b: b.startswith(b"\xff\xd8\xff"),
    "image/webp": lambda b: len(b) > 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP",
}

# The practice accounts' passwords, by the mark 05_profiles.sql puts in their metadata. They are already printed
# in database/02_seed.sql; nothing here is a real password.
PRACTICE_PASSWORDS = {"alice": "alice-practice", "bob": "bob-practice"}


def _remember_practice_password(conn, user_id: str, password: str) -> None:
    """On the two PRACTICE accounts only, keep the password in plain text so the sign-in page can show it.

    PostgreSQL keeps only a bcrypt hash, which nobody can read back, so the website saves the password it was just
    given (on a successful sign-in or password change) in auth.users' metadata: {"practice_password": "..."}.
    The seed's own password needs no copy, so it removes the key instead. Every other account is left alone: a
    real password is never stored in plain text."""
    row = conn.execute(
        "SELECT raw_user_meta_data->>'practice' AS practice, raw_user_meta_data->>'practice_password' AS saved "
        "FROM auth.users WHERE id = %s",
        [user_id],
    ).fetchone()
    if row is None or row["practice"] not in PRACTICE_PASSWORDS:
        return
    if password == PRACTICE_PASSWORDS[row["practice"]]:
        if row["saved"] is not None:
            conn.execute("UPDATE auth.users SET raw_user_meta_data = raw_user_meta_data - 'practice_password' "
                         "WHERE id = %s", [user_id])
    elif password != row["saved"]:
        conn.execute("UPDATE auth.users SET raw_user_meta_data = raw_user_meta_data || "
                     "jsonb_build_object('practice_password', %s::text) WHERE id = %s", [password, user_id])


def remember_practice_password(user_id: str, password: str) -> None:
    """Called after a successful sign-in, so a password set elsewhere (for example by an administrator) shows up too."""
    with db.as_owner() as conn:
        _remember_practice_password(conn, user_id, password)


def _practice(user_id: str) -> str | None:
    """"alice" or "bob" for the two shared practice accounts (05_profiles.sql marks them), else None."""
    with db.as_owner() as conn:
        row = conn.execute("SELECT raw_user_meta_data->>'practice' AS mark FROM auth.users WHERE id = %s",
                           [user_id]).fetchone()
    return row["mark"] if row and row["mark"] in PRACTICE_PASSWORDS else None


def _refuse_if_locked(user_id: str) -> None:
    """On the public site, nobody may change a practice account's name, email or password: anyone can sign in to
    them, so one visitor could otherwise lock the next one out or rename the account to something offensive."""
    if config.online() and _practice(user_id):
        raise NotAllowed("On the public site, Alice's and Bob's name, email and password can't be changed: they're "
                         "shared by everyone. Make your own account to try it.")


def _ensure(conn) -> None:
    """Accounts made after 05_profiles.sql get their profile row the first time it's needed."""
    conn.execute("INSERT INTO public.profiles (user_id) VALUES (DEFAULT) ON CONFLICT (user_id) DO NOTHING")


def get(user_id: str, email: str) -> dict:
    with db.as_role("authenticated", user_id) as conn:
        _ensure(conn)
        row = conn.execute(
            "SELECT display_name, avatar IS NOT NULL AS has_avatar, avatar_preset, "
            "floor(extract(epoch FROM updated_at))::bigint AS version FROM public.profiles"
        ).fetchone()
    practice = _practice(user_id) is not None
    # practice: only drawn pictures; locked: name, email and password can't change (public site only)
    return {"email": email, **row, "practice": practice, "locked": practice and config.online()}


def set_name(user_id: str, email: str, name) -> dict:
    if not isinstance(name, str):
        raise ValueError("display_name must be text.")
    name = name.strip()
    if len(name) > MAX_NAME:
        raise ValueError(f"A name has at most {MAX_NAME} characters.")
    _refuse_if_locked(user_id)
    with db.as_role("authenticated", user_id) as conn:
        _ensure(conn)
        conn.execute("UPDATE public.profiles SET display_name = %s, updated_at = now()", [name])
    return get(user_id, email)


def set_avatar(user_id: str, email: str, data: bytes, content_type: str) -> dict:
    content_type = (content_type or "").split(";")[0].strip().lower()
    if content_type not in SIGNATURES:
        raise ValueError("A picture must be PNG, JPEG or WebP.")
    if not data:
        raise ValueError("The picture is empty.")
    if len(data) > MAX_AVATAR:
        raise ValueError("A picture is at most 512 KB.")
    if not SIGNATURES[content_type](data):
        raise ValueError("That file isn't the kind of picture it says it is.")
    if _practice(user_id):
        raise NotAllowed("Alice and Bob are shared practice accounts, so their picture can only be one of the drawn "
                         "pictures. Make your own account to upload a photo.")
    with db.as_role("authenticated", user_id) as conn:
        _ensure(conn)
        conn.execute("UPDATE public.profiles SET avatar = %s, avatar_type = %s, avatar_preset = NULL, "
                     "updated_at = now()", [data, content_type])
    return get(user_id, email)


def set_preset(user_id: str, email: str, preset) -> dict:
    """Use one of the website's drawn pictures. Every account may; for Alice and Bob it's the only kind."""
    if preset not in PRESETS:
        raise ValueError("Pick one of the drawn pictures.")
    with db.as_role("authenticated", user_id) as conn:
        _ensure(conn)
        conn.execute("UPDATE public.profiles SET avatar = NULL, avatar_type = NULL, avatar_preset = %s, "
                     "updated_at = now()", [preset])
    return get(user_id, email)


def clear_avatar(user_id: str, email: str) -> dict:
    with db.as_role("authenticated", user_id) as conn:
        _ensure(conn)
        conn.execute("UPDATE public.profiles SET avatar = NULL, avatar_type = NULL, avatar_preset = NULL, "
                     "updated_at = now()")
    return get(user_id, email)


def avatar(user_id: str) -> tuple[bytes, str] | None:
    with db.as_role("authenticated", user_id) as conn:
        row = conn.execute("SELECT avatar, avatar_type FROM public.profiles WHERE avatar IS NOT NULL").fetchone()
    return (bytes(row["avatar"]), row["avatar_type"]) if row else None


def change_email(user_id: str, new_email, password) -> str:
    """Change the sign-in email in auth.users, after checking the current password. Returns the new email."""
    if not isinstance(new_email, str) or not isinstance(password, str):
        raise auth.AuthError("Enter the new email and your current password.")
    new_email = new_email.strip().lower()
    if not auth.EMAIL.match(new_email):
        raise auth.AuthError("Enter an email address such as you@example.com.")
    _refuse_if_locked(user_id)
    try:
        with db.as_owner() as conn:
            row = conn.execute(
                "UPDATE auth.users SET email = %s, updated_at = now() "
                "WHERE id = %s AND encrypted_password = extensions.crypt(%s, encrypted_password) RETURNING email",
                [new_email, user_id, password],
            ).fetchone()
    except psycopg.errors.UniqueViolation:
        raise auth.AuthError("That email already has an account.") from None
    if row is None:
        raise auth.AuthError("Your current password isn't right, so the email wasn't changed.")
    return row["email"]


MAX_PASSWORD_BYTES = 72  # bcrypt ignores anything longer, so a longer password would be silently cut


def change_password(user_id: str, current, new, again=None) -> None:
    """Change the password in auth.users, after checking the current one. PostgreSQL hashes the new one with bcrypt
    (extensions.crypt + gen_salt('bf')), exactly as sign-up does."""
    if not all(isinstance(x, str) for x in (current, new)) or (again is not None and not isinstance(again, str)):
        raise auth.AuthError("Enter your current password and the new one.")
    if again is not None and new != again:
        raise auth.AuthError("The two new passwords aren't the same.")
    if len(new) < auth.MIN_PASSWORD:
        raise auth.AuthError(f"Use a new password of at least {auth.MIN_PASSWORD} characters.")
    if len(new.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise auth.AuthError(f"Use a new password of at most {MAX_PASSWORD_BYTES} bytes (bcrypt's limit).")
    if new == current:
        raise auth.AuthError("The new password is the same as the current one.")
    _refuse_if_locked(user_id)
    with db.as_owner() as conn:
        row = conn.execute(
            "UPDATE auth.users SET encrypted_password = extensions.crypt(%s, extensions.gen_salt('bf')), "
            "updated_at = now() "
            "WHERE id = %s AND encrypted_password = extensions.crypt(%s, encrypted_password) RETURNING id",
            [new, user_id, current],
        ).fetchone()
        if row is not None:
            _remember_practice_password(conn, user_id, new)
    if row is None:
        raise auth.AuthError("Your current password isn't right, so the password wasn't changed.")


def set_forgotten_password(user_id: str, new, again) -> None:
    """Give an account a new password WITHOUT the current one: only for a finished forgotten-password check
    (backend/password_reset.py decides who may). Same rules and the same bcrypt hashing as change_password.

    The practice accounts (Alice, Bob) may use it too, even on the public site: their new password goes straight
    onto the sign-in card for everyone, so a reset there teaches the feature without locking anybody out."""
    if not isinstance(new, str) or not isinstance(again, str):
        raise auth.AuthError("Type the new password twice.")
    if new != again:
        raise auth.AuthError("The two new passwords aren't the same.")
    if len(new) < auth.MIN_PASSWORD:
        raise auth.AuthError(f"Use a new password of at least {auth.MIN_PASSWORD} characters.")
    if len(new.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise auth.AuthError(f"Use a new password of at most {MAX_PASSWORD_BYTES} bytes (bcrypt's limit).")
    if _practice(user_id):
        # Alice's and Bob's password is shown to everyone on the sign-in card, so it has to be fit to show.
        try:
            moderation.check(new, "password")
        except ValueError:
            raise auth.AuthError("Alice's and Bob's passwords are shown to everyone on the sign-in card, so pick one "
                                 "without links, email addresses or rude words.") from None
    with db.as_owner() as conn:
        conn.execute(
            "UPDATE auth.users SET encrypted_password = extensions.crypt(%s, extensions.gen_salt('bf')), "
            "updated_at = now() WHERE id = %s", [new, user_id])
        # On a practice account the sign-in card then shows the new password, so nobody else is locked out.
        _remember_practice_password(conn, user_id, new)


def practice_users() -> list[dict]:
    """The practice accounts as they are NOW, for the sign-in page's hint: if Alice changes her email on the
    website, the hint shows the new one. Read as the owner, because anon may not read auth.users.

    The password shown is the one that works NOW: the saved copy from the last change or sign-in on the website
    (see _remember_practice_password), else the seed's. PostgreSQL checks each against the stored hash. If neither
    works (an administrator reset it, and nobody has signed in with the new one yet), "password" is None.
    """
    with db.as_owner() as conn:
        rows = conn.execute(
            "SELECT email, raw_user_meta_data->>'practice' AS practice, "
            "raw_user_meta_data->>'practice_password' AS saved, encrypted_password FROM auth.users "
            "WHERE raw_user_meta_data ? 'practice' ORDER BY raw_user_meta_data->>'practice'"
        ).fetchall()
        result = []
        for r in rows:
            seed = PRACTICE_PASSWORDS.get(r["practice"])
            if seed is None:
                continue
            shown = None
            for candidate in (r["saved"], seed):
                if candidate and conn.execute(
                    "SELECT %s = extensions.crypt(%s, %s) AS ok", [r["encrypted_password"], candidate, r["encrypted_password"]]
                ).fetchone()["ok"]:
                    shown = candidate
                    break
            result.append({"email": r["email"], "password": shown})
    return result
