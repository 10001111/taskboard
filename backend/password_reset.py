# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""Forgot your password? A reset that only works on a computer where you have signed in before.

A real website emails a code. This practice site has no email, so the code goes to the browser instead: the page
prints it in the browser's console (F12, then Console). That alone would be dangerous, because whoever asks gets the
code, and anyone can type anyone's email. So a reset is tied to a remembered computer:

1. Every successful sign-in or sign-up leaves a "device" cookie in that browser: a signed list of the accounts that
   signed in there. It's signed with SECRET_KEY, so nobody can write their own, and it's HttpOnly, so scripts can't
   read it.
2. Asking for a code only works if this browser's device cookie names the account. A stranger on another computer
   has no such cookie, so they get no code. The answer is the same whether the email exists or not, so nobody can
   use the form to find out who has an account.
3. The 6-digit code lives only in this browser's own session cookie (signed, HttpOnly, gone when the browser
   closes). No other computer can see it, because it isn't stored anywhere else: not in the database, not in a log.
4. The code lasts 10 minutes and allows 5 wrong tries. Typing it with the right email unlocks one thing: choosing a
   new password, within the next 10 minutes.

The practice accounts (Alice, Bob) work the same way, as soon as this browser has signed in to them once. Their
new password then shows on the sign-in card for everyone (profiles.set_forgotten_password), so nobody is locked out.

Two limits, said plainly: someone using YOUR browser on YOUR computer could do the same as you, and browsers that
are already signed in elsewhere stay signed in (each session lives in its own browser's cookie, not on the server).
"""
import hmac
import secrets
import time
from datetime import datetime, timezone

from itsdangerous import BadSignature, URLSafeSerializer

import auth
import db
import profiles

DEVICE_COOKIE = "taskboard_device"
DEVICE_DAYS = 365
DEVICE_ACCOUNTS = 10          # accounts remembered per browser; the oldest drops off
CODE_MINUTES = 10
MAX_TRIES = 5
SECONDS_BETWEEN_CODES = 30

NOT_HERE = ("This browser hasn't signed in to an account with that email, so it can't reset its password here. A "
            "reset only works on a computer where you've signed in before: that's how the site knows the request "
            "comes from you.")


class ResetError(Exception):
    """A step the visitor can fix: the message is safe to show them (answered with 400)."""


# --- the remembered computer ----------------------------------------------------------------------------

def _signer(secret: str) -> URLSafeSerializer:
    return URLSafeSerializer(secret, salt="taskboard-device")


def device_accounts(secret: str, cookie: str | None) -> list[str]:
    """The account ids that have signed in on this browser, or [] when the cookie is missing or forged."""
    if not cookie:
        return []
    try:
        data = _signer(secret).loads(cookie)
    except BadSignature:
        return []
    ids = data.get("ids") if isinstance(data, dict) else None
    return [i for i in ids if isinstance(i, str)] if isinstance(ids, list) else []


def remember_device(response, secret: str, cookie: str | None, user_id: str, secure: bool) -> None:
    """After a sign-in or sign-up: add the account to this browser's device cookie (newest first)."""
    ids = [user_id] + [i for i in device_accounts(secret, cookie) if i != user_id]
    response.set_cookie(DEVICE_COOKIE, _signer(secret).dumps({"ids": ids[:DEVICE_ACCOUNTS]}),
                        max_age=DEVICE_DAYS * 24 * 3600, httponly=True, secure=secure, samesite="Lax")


# --- the reset, kept in this browser's session ----------------------------------------------------------

def _current(session) -> dict | None:
    reset = session.get("reset")
    if not isinstance(reset, dict):
        return None
    if time.time() > reset.get("expires", 0):
        session.pop("reset", None)
        return None
    return reset


def status(session) -> dict:
    """What the page needs: is a reset waiting, for which email, until when, and (until it's used) the code."""
    reset = _current(session)
    if not reset:
        return {"active": False}
    return {
        "active": True,
        "email": reset["email"],
        "verified": reset["verified"],
        "practice": reset.get("practice", False),  # Alice or Bob: the new password will show on the sign-in card
        "code": None if reset["verified"] else reset["code"],
        "expires_at": datetime.fromtimestamp(reset["expires"], timezone.utc).isoformat(),
    }


def start(session, email, device_ids: list[str]) -> dict:
    """Make a 6-digit code for this browser, if this browser has signed in to that account before."""
    email = email.strip().lower() if isinstance(email, str) else ""
    if not auth.EMAIL.match(email):
        raise ResetError("Enter your account's email, such as you@example.com.")
    waiting = session.get("reset")
    if isinstance(waiting, dict) and time.time() - waiting.get("sent", 0) < SECONDS_BETWEEN_CODES:
        raise ResetError(f"A code was made a moment ago: look for it in the console first. A new one can be made "
                         f"after {SECONDS_BETWEEN_CODES} seconds.")
    with db.as_owner() as conn:
        row = conn.execute("SELECT id::text AS id, email FROM auth.users WHERE email = %s", [email]).fetchone()
    if row is None or row["id"] not in device_ids:
        raise ResetError(NOT_HERE)
    now = time.time()
    session["reset"] = {
        "uid": row["id"], "email": row["email"], "practice": bool(profiles._practice(row["id"])),
        "code": f"{secrets.randbelow(10 ** 6):06d}",
        "sent": now, "expires": now + CODE_MINUTES * 60, "tries": 0, "verified": False,
    }
    return status(session)


def verify(session, email, code) -> dict:
    """Check the email and the code together. Right: the next step (a new password) opens. Wrong: one try used."""
    reset = _current(session)
    if not reset:
        raise ResetError("No reset is waiting in this browser, or its 10 minutes ran out. Ask for a new code.")
    if reset["verified"]:
        return status(session)
    email = email.strip().lower() if isinstance(email, str) else ""
    code = code.strip() if isinstance(code, str) else ""
    right_code = len(code) == 6 and code.isascii() and code.isdigit() and hmac.compare_digest(code, reset["code"])
    if email != reset["email"] or not right_code:
        reset["tries"] += 1
        if reset["tries"] >= MAX_TRIES:
            session.pop("reset", None)
            raise ResetError(f"That was wrong {MAX_TRIES} times, so this code is cancelled: guessing gets nowhere. "
                             "Ask for a new code.")
        session["reset"] = reset
        left = MAX_TRIES - reset["tries"]
        raise ResetError(f"That email and code don't match. {left} {'try' if left == 1 else 'tries'} left.")
    reset["verified"] = True
    reset["expires"] = time.time() + CODE_MINUTES * 60
    session["reset"] = reset
    return status(session)


def finish(session, new, again) -> dict:
    """Save the new password: only after the code was typed right, in this same browser."""
    reset = _current(session)
    if not reset or not reset["verified"]:
        raise ResetError("Type your email and code first: that's how the site knows this is your account.")
    profiles.set_forgotten_password(reset["uid"], new, again)
    session.pop("reset", None)
    return {"email": reset["email"]}


def cancel(session) -> None:
    session.pop("reset", None)
