# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""Signing up and signing in, against auth.users: the same table PgVault's Authentication page manages.

Passwords are never stored as typed. PostgreSQL's pgcrypto hashes them with bcrypt
(extensions.crypt(password, extensions.gen_salt('bf'))), exactly as PgVault does, so:
* a user you add on PgVault's Authentication page can sign in here, and
* a user who signs up here shows up there (and PgVault's "Test sign-in" works for them).
"""
import re

import db

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD = 8


class AuthError(Exception):
    """A sign-up or sign-in the user can fix: the message is safe to show them."""


def _check(email: str, password: str) -> str:
    email = (email or "").strip().lower()
    if not EMAIL.match(email):
        raise AuthError("Enter an email address such as you@example.com.")
    if len(password or "") < MIN_PASSWORD:
        raise AuthError(f"Use a password of at least {MIN_PASSWORD} characters.")
    return email


def sign_up(email: str, password: str, max_accounts: int | None = None) -> dict:
    email = _check(email, password)
    with db.as_owner() as conn:
        if max_accounts and conn.execute("SELECT count(*) AS n FROM auth.users").fetchone()["n"] >= max_accounts:
            raise AuthError("The public site has as many accounts as it can hold. Use Alice or Bob instead.")
        row = conn.execute(
            "INSERT INTO auth.users (email, encrypted_password) "
            "VALUES (%s, extensions.crypt(%s, extensions.gen_salt('bf'))) "
            "ON CONFLICT (email) DO NOTHING RETURNING id::text AS id, email",
            [email, password],
        ).fetchone()
    if row is None:
        raise AuthError("That email already has an account. Sign in instead.")
    return row


def sign_in(email: str, password: str) -> dict:
    email = (email or "").strip().lower()
    with db.as_owner() as conn:
        row = conn.execute(
            "SELECT id::text AS id, email, coalesce(banned_until > now(), false) AS banned FROM auth.users "
            "WHERE email = %s AND encrypted_password = extensions.crypt(%s, encrypted_password)",
            [email, password or ""],
        ).fetchone()
        if row is None:
            # The same message whether the email or the password was wrong, so nobody can probe for accounts.
            raise AuthError("Wrong email or password.")
        if row["banned"]:
            raise AuthError("This account is banned for now.")  # PgVault's Ban button sets banned_until
        conn.execute("UPDATE auth.users SET last_sign_in_at = now() WHERE id = %s", [row["id"]])
    return {"id": row["id"], "email": row["email"]}
