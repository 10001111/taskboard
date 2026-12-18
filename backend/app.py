# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""The web layer: Flask routes. Start the website with:  python backend/app.py

It does three jobs:
1. serves the frontend (the files in ../frontend) at http://127.0.0.1:5000/
2. answers the frontend's API calls under /api/... with JSON
3. remembers who is signed in, in a signed cookie (Flask's session)

Routes stay thin: they read the request, call auth.py or board.py, and turn the answer (or the error)
into JSON. The rules live in board.py and, above all, in the database's Row Level Security.
"""
import logging
import time
from functools import wraps

import psycopg
from flask import Flask, Response, jsonify, request, send_from_directory, session

import auth
import board
import cache
import chat
import config
import copies
import db
import password_reset
import profiles

settings = config.load()
db.init(settings.database_url)
cache.init(settings.redis_url)

FRONTEND = config.ROOT / "frontend"
# The official website. Copies of the page running anywhere else report their address to it (/api/ping below).
HOME = "https://taskboard-six-iota.vercel.app"
app = Flask(__name__, static_folder=str(FRONTEND), static_url_path="")
app.secret_key = settings.secret_key
# Online the site is served over HTTPS only, so the session cookie may never travel over plain HTTP.
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=config.online())
log = logging.getLogger("taskboard")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")


# --- helpers -----------------------------------------------------------------------------------

@app.after_request
def security_headers(response):
    """Headers that make a copied or faked page harder to build on top of this one, and scripts harder to inject:
    no other site may show this one in a frame (so nobody can wrap it in a look-alike), only this site's own
    scripts run, and the browser never guesses a file's type. The page may call only this site and HOME, so a copy
    of the whole website, headers and all, can still report where it runs."""
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    # The site never needs the camera, microphone or location, so the browser refuses them even to injected code;
    # and a page this site opens in a new tab can't reach back into it.
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    # Online, HTTPS only: the browser remembers for two years never to use plain HTTP here. (Vercel sends the same
    # header on its own; saying it here too keeps it if the site ever moves to another host.)
    if config.online():
        response.headers.setdefault("Strict-Transport-Security", "max-age=63072000; includeSubDomains")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        f"connect-src 'self' {HOME}; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'",
    )
    return response


def signed_in(view):
    """Only for signed-in users; everyone else gets 401."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify(error="Sign in first."), 401
        return view(*args, **kwargs)
    return wrapper


def body() -> dict:
    """The JSON the frontend sent. Requiring JSON also stops a plain HTML form on another site from posting here."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@app.errorhandler(psycopg.errors.QueryCanceled)
def query_cancelled(exc):
    # Raised when a database administrator cancels the query, or when the 30-second statement_timeout runs out.
    log.warning("query cancelled: %s", str(exc).splitlines()[0] if str(exc) else "")
    return jsonify(error="The database stopped this request: it took longer than the 30-second limit, or an "
                         "administrator cancelled it. Nothing was half-saved; please try again."), 503


@app.errorhandler(psycopg.errors.UndefinedColumn)
def database_not_upgraded(exc):
    # The board needs the columns that database/04_kanban_upgrade.sql adds (status, position, description, due_at).
    log.error("database not upgraded: %s", str(exc).splitlines()[0] if str(exc) else "")
    if "avatar_preset" in str(exc):
        return jsonify(error="The website's database is missing an update (database/06_avatar_presets.sql). "
                             "Please tell the site's owner; your data is safe in the meantime."), 500
    return jsonify(error="The website's database is missing an update (database/04_kanban_upgrade.sql). "
                         "Please tell the site's owner; your data is safe in the meantime."), 500


@app.errorhandler(psycopg.errors.UndefinedTable)
def table_missing(exc):
    # Profiles, chat messages and chat presence each have their own database upgrade.
    log.error("table missing: %s", str(exc).splitlines()[0] if str(exc) else "")
    file = ("13_chat_reset.sql" if "chat_resets" in str(exc)
            else "10_chat_name_suffixes.sql" if "chat_identities" in str(exc)
            else "08_chat_presence.sql" if "chat_presence" in str(exc)
            else "07_chat.sql" if "chat_messages" in str(exc) else "05_profiles.sql")
    return jsonify(error=f"The website's database is missing an update (database/{file}). "
                         "Please tell the site's owner; your data is safe in the meantime."), 500


@app.errorhandler(psycopg.Error)
def database_error(exc):
    # Log the details for you (in the terminal); tell the browser only something generic.
    log.error("database error: %s: %s", type(exc).__name__, str(exc).splitlines()[0] if str(exc) else "")
    return jsonify(error="The database refused or failed. See the backend's terminal for details."), 500


@app.errorhandler(board.NotFound)
def not_found(_exc):
    return jsonify(error="Not found."), 404


@app.errorhandler(ValueError)
def bad_value(exc):
    return jsonify(error=str(exc)), 400


@app.errorhandler(auth.AuthError)
def auth_error(exc):
    return jsonify(error=str(exc)), 400


@app.errorhandler(password_reset.ResetError)
def reset_error(exc):
    return jsonify(error=str(exc)), 400


@app.errorhandler(profiles.NotAllowed)
def not_allowed(exc):
    return jsonify(error=str(exc)), 403


# --- pages ---------------------------------------------------------------------------------------

@app.get("/")
def index():
    cache.count_visit()
    return send_from_directory(FRONTEND, "index.html")


@app.get("/favicon.ico")
def favicon():
    """Browsers ask for /favicon.ico on their own (on error pages too, which have no <link rel="icon">):
    answer with the site's one icon, the SVG, instead of a 404 in the console."""
    return send_from_directory(FRONTEND, "favicon.svg", mimetype="image/svg+xml")


# --- API: public -----------------------------------------------------------------------------------

@app.get("/api/health")
def health():
    info = db.ping()
    return jsonify(ok=True, redis=cache.enabled(), online=config.online(), **info)


@app.get("/api/announcements")
def announcements():
    return jsonify(board.announcements())


@app.post("/api/slow")
def slow():
    """Testing aid: holds one database query open for a few seconds, to show how the page behaves when the
    database is slow, and so a database administrator can see (and cancel) a query from the website."""
    if config.online():  # on the public site anyone could use it to tie up the database
        raise profiles.NotAllowed("The slow query is a testing tool for your own computer; it's off on the public site.")
    try:
        seconds = int(body().get("seconds", 15))
    except (TypeError, ValueError):
        raise ValueError("seconds must be a number.") from None
    if not 1 <= seconds <= 25:
        raise ValueError("seconds must be from 1 to 25.")
    return jsonify(db.slow_query(seconds))


@app.get("/api/stats")
def stats():
    return jsonify(visits=cache.visits(), redis=cache.enabled())


@app.post("/api/ping")
def report_copy():
    """A copy of the page at another address reports it here (backend/copies.py explains). The body is the page's
    address as plain text, the way navigator.sendBeacon sends it. The copy is answered with an empty 204."""
    data = request.stream.read(copies.MAX_BODY + 1)
    if len(data) <= copies.MAX_BODY:
        copies.record(request.headers.get("Origin"), data.decode("utf-8", "replace"))
    return "", 204


# --- API: accounts -----------------------------------------------------------------------------------

@app.post("/api/signup")
def signup():
    data = body()
    user = auth.sign_up(data.get("email", ""), data.get("password", ""), settings.max_accounts)
    session.clear()
    session["user_id"], session["email"] = user["id"], user["email"]
    session["chat_sender"] = chat.new_sender()
    return _remember_this_computer(jsonify(user), user["id"]), 201


@app.post("/api/signin")
def signin():
    data = body()
    user = auth.sign_in(data.get("email", ""), data.get("password", ""))
    profiles.remember_practice_password(user["id"], data.get("password", ""))  # practice accounts only
    session.clear()
    session["user_id"], session["email"] = user["id"], user["email"]
    session["chat_sender"] = chat.new_sender()
    return _remember_this_computer(jsonify(user), user["id"])


def _remember_this_computer(response, user_id):
    """This browser now counts as one of the account's computers: only here can a forgotten password be reset."""
    password_reset.remember_device(response, settings.secret_key, request.cookies.get(password_reset.DEVICE_COOKIE),
                                   user_id, secure=config.online())
    return response


@app.post("/api/signout")
def signout():
    session.clear()
    return jsonify(ok=True)


# --- API: forgot your password (backend/password_reset.py explains why it only works on your own computer) ------

@app.get("/api/password-reset")
def reset_status():
    """Is a reset waiting in THIS browser? The page asks on every load, to show the notice and print the code."""
    return jsonify(password_reset.status(session))


@app.post("/api/password-reset")
def reset_start():
    devices = password_reset.device_accounts(settings.secret_key, request.cookies.get(password_reset.DEVICE_COOKIE))
    return jsonify(password_reset.start(session, body().get("email"), devices))


@app.post("/api/password-reset/verify")
def reset_verify():
    data = body()
    return jsonify(password_reset.verify(session, data.get("email"), data.get("code")))


@app.post("/api/password-reset/finish")
def reset_finish():
    data = body()
    return jsonify(password_reset.finish(session, data.get("new_password"), data.get("new_password_again")))


@app.delete("/api/password-reset")
def reset_cancel():
    password_reset.cancel(session)
    return jsonify(ok=True)


@app.get("/api/practice-users")
def practice_users():
    """The practice accounts' current emails, for the sign-in page. They follow any email change."""
    return jsonify(profiles.practice_users())


@app.get("/api/me")
def me():
    if "user_id" not in session:
        return jsonify(user=None)
    return jsonify(user={"id": session["user_id"], "email": session["email"]})


# --- API: the board (signed in only) -----------------------------------------------------------------

@app.get("/api/board")
@signed_in
def get_board():
    return jsonify(board.get_board(session["user_id"]))


@app.post("/api/lists")
@signed_in
def create_list():
    return jsonify(board.create_list(session["user_id"], body().get("name", ""))), 201


@app.delete("/api/lists/<int:list_id>")
@signed_in
def delete_list(list_id):
    board.delete_list(session["user_id"], list_id)
    return jsonify(ok=True)


@app.post("/api/tasks")
@signed_in
def create_task():
    data = body()
    try:
        list_id = int(data.get("list_id"))
    except (TypeError, ValueError):
        raise ValueError("list_id must be a number.") from None
    return jsonify(board.create_task(
        session["user_id"], list_id, data.get("title", ""), data.get("priority"),
        description=data.get("description"), due_at=data.get("due_at"), status=data.get("status") or "todo",
    )), 201


@app.patch("/api/tasks/<int:task_id>")
@signed_in
def update_task(task_id):
    """Send only what changes, for example {"status": "doing"} when a card is dragged to In progress,
    {"done": true} when it's ticked, or {"description": "...", "due_at": "2026-12-04T17:00:00Z"}."""
    data = body()
    allowed = {"title", "status", "done", "priority", "description", "due_at"}
    return jsonify(board.update_task(session["user_id"], task_id, {k: v for k, v in data.items() if k in allowed}))


@app.delete("/api/tasks/<int:task_id>")
@signed_in
def delete_task(task_id):
    board.delete_task(session["user_id"], task_id)
    return jsonify(ok=True)


# --- API: your profile (signed in only) ---------------------------------------------------------------

@app.get("/api/profile")
@signed_in
def get_profile():
    return jsonify(profiles.get(session["user_id"], session["email"]))


@app.patch("/api/profile")
@signed_in
def update_profile():
    return jsonify(profiles.set_name(session["user_id"], session["email"], body().get("display_name", "")))


@app.post("/api/profile/email")
@signed_in
def change_email():
    data = body()
    session["email"] = profiles.change_email(session["user_id"], data.get("email"), data.get("password"))
    return jsonify(profiles.get(session["user_id"], session["email"]))


@app.post("/api/profile/password")
@signed_in
def change_password():
    data = body()
    profiles.change_password(session["user_id"], data.get("current_password"), data.get("new_password"),
                             data.get("new_password_again"))
    return jsonify(ok=True)


@app.get("/api/profile/avatar")
@signed_in
def get_avatar():
    found = profiles.avatar(session["user_id"])
    if found is None:
        return jsonify(error="No picture yet."), 404
    data, content_type = found
    response = Response(data, mimetype=content_type)
    response.headers["X-Content-Type-Options"] = "nosniff"  # the browser must not guess another type
    response.headers["Cache-Control"] = "private, max-age=3600"  # the page adds ?v=<version> after a change
    return response


@app.put("/api/profile/avatar")
@signed_in
def put_avatar():
    # The picture is the request body itself, sent with its type (image/png, image/jpeg or image/webp).
    if (request.content_length or 0) > profiles.MAX_AVATAR:
        raise ValueError("A picture is at most 512 KB.")
    return jsonify(profiles.set_avatar(session["user_id"], session["email"],
                                      request.get_data(cache=False), request.content_type))


@app.put("/api/profile/avatar-preset")
@signed_in
def put_avatar_preset():
    """Use one of the drawn pictures: {"preset": "fox"}."""
    return jsonify(profiles.set_preset(session["user_id"], session["email"], body().get("preset")))


@app.delete("/api/profile/avatar")
@signed_in
def delete_avatar():
    return jsonify(profiles.clear_avatar(session["user_id"], session["email"]))


# --- API: chat rooms (backend/chat.py) -----------------------------------------------------------------

def _chat_sender() -> str:
    """This visitor's random sender id, kept in their signed cookie."""
    if "chat_sender" not in session:
        session["chat_sender"] = chat.new_sender()
    return session["chat_sender"]


@app.get("/api/chat")
@signed_in
def get_chat():
    """The room's messages. ?after=<id> returns only newer ones, so the page can ask every few seconds cheaply."""
    try:
        after = max(0, int(request.args.get("after", 0)))
    except ValueError:
        raise ValueError("after must be a number.") from None
    return jsonify(chat.messages(session["user_id"], session.get("chat_sender"), after))


@app.post("/api/chat")
@signed_in
def post_chat():
    """Send a message: {"nickname": "Sam", "body": "Hello!"}."""
    data = body()
    message = chat.post(session["user_id"], _chat_sender(), data.get("nickname"), data.get("body"),
                        session.get("chat_last_sent"))
    session["chat_last_sent"] = time.time()
    return jsonify(message), 201


@app.delete("/api/chat")
@signed_in
def reset_chat():
    """Empty the members' room: every message goes, for everyone in it. Registered accounts only (403 for Alice and
    Bob, whose rooms anyone can join)."""
    return jsonify(chat.reset(session["user_id"]))


@app.post("/api/chat/presence")
@signed_in
def chat_presence():
    data = body()
    return jsonify(chat.presence(session["user_id"], _chat_sender(), data.get("nickname"),
                                 data.get("idle_seconds")))


if __name__ == "__main__":
    # 127.0.0.1 only: the website is reachable from this computer, not from the network.
    print(f"Taskboard: open http://127.0.0.1:{settings.port}/  (Ctrl+C stops it)")
    app.run(host="127.0.0.1", port=settings.port, debug=False)
