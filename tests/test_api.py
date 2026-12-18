# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""Checks that the website and its Row Level Security work, through the real API and a real database.

Run (from the example-website folder):
    python -m pip install pytest
    python -m pytest tests -v

It uses the database in your .env (DATABASE_URL) with the sample data from database/02_seed.sql and the
Kanban upgrade from database/04_kanban_upgrade.sql, and it cleans up after itself: the accounts it creates are
deleted at the end. Skipped if .env isn't set up. Set TASKBOARD_TEST_DATABASE_URL to test another database.
"""
import os
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

if os.environ.get("TASKBOARD_TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TASKBOARD_TEST_DATABASE_URL"]  # wins over .env (load_dotenv won't override)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

try:
    import app as website  # noqa: E402  (reads .env when imported)
except Exception as exc:  # config.SettingsError, or no database
    pytest.skip(f"the website can't start: {exc}", allow_module_level=True)


@pytest.fixture()
def client():
    website.app.config.update(TESTING=True)
    return website.app.test_client()


def sign_in(client, email, password):
    answer = client.post("/api/signin", json={"email": email, "password": password})
    assert answer.status_code == 200, answer.get_json()


def practice(name: str) -> tuple[str, str]:
    """A practice account's CURRENT email and its practice password. The emails can change on the website's
    Profile card (05_profiles.sql marks the accounts), so the tests look them up instead of assuming the seed's."""
    with website.db.as_owner() as conn:
        row = conn.execute(
            "SELECT email, raw_user_meta_data->>'practice_password' AS saved, encrypted_password FROM auth.users "
            "WHERE raw_user_meta_data->>'practice' = %s OR email = %s ORDER BY (raw_user_meta_data ? 'practice') DESC LIMIT 1",
            [name, f"{name}@example.com"],
        ).fetchone()
        for password in (row and row["saved"], f"{name}-practice"):
            if row and password and conn.execute("SELECT %s = extensions.crypt(%s, %s) AS ok", [
                    row["encrypted_password"], password, row["encrypted_password"]]).fetchone()["ok"]:
                return row["email"], password
    pytest.skip(f"the practice account {name!r} is missing or its password is unknown")


def sign_in_as(client, name: str) -> str:
    email, password = practice(name)
    sign_in(client, email, password)
    return email


def test_health(client):
    answer = client.get("/api/health").get_json()
    assert answer["ok"] is True


@pytest.mark.parametrize(("host", "provider"), [
    ("ep-example.us-east-2.aws.neon.tech", "Neon"),
    ("ep-example-pooler.us-east-2.aws.neon.tech", "Neon"),
    ("localhost", None),
    ("neon.tech.example.com", None),
])
def test_health_identifies_actual_database_provider(client, monkeypatch, host, provider):
    row = {"database": "test", "server_version": "18.7"}
    conn = SimpleNamespace(info=SimpleNamespace(host=host),
                           execute=lambda _query: SimpleNamespace(fetchone=lambda: row))

    @contextmanager
    def fake_connection():
        yield conn

    monkeypatch.setattr(website.db, "as_owner", fake_connection)
    result = client.get("/api/health").get_json()
    assert result["provider"] == provider
    assert result["server_version"] == "18.7"
    assert host not in str(result)


def test_favicon_ico_is_the_site_icon(client):
    answer = client.get("/favicon.ico")
    assert answer.status_code == 200 and answer.mimetype == "image/svg+xml"
    assert answer.data == (website.FRONTEND / "favicon.svg").read_bytes()
    answer.close()


def test_anyone_reads_announcements(client):
    assert len(client.get("/api/announcements").get_json()) >= 1


def test_sample_announcements_follow_practice_profile_names(client, monkeypatch):
    monkeypatch.delenv("TASKBOARD_ONLINE", raising=False)
    rows = [
        {"id": 1, "title": "Welcome to Taskboard",
         "body": "A simple board for your tasks. Look around as {{practice_alice}} or {{practice_bob}} "
                 "(the sign-in card shows their passwords), then make your own account.", "published_at": ""},
        {"id": 2, "title": "Custom", "body": "Alice and Bob wrote {{practice_alice}}.", "published_at": ""},
    ]
    monkeypatch.setattr(website.board.cache, "get_json", lambda _key: rows)
    alice = website.app.test_client()
    bob = website.app.test_client()
    sign_in_as(alice, "alice")
    sign_in_as(bob, "bob")
    old_alice = alice.get("/api/profile").get_json()["display_name"]
    old_bob = bob.get("/api/profile").get_json()["display_name"]
    try:
        assert alice.patch("/api/profile", json={"display_name": "Bob Smith"}).status_code == 200
        bob_name = old_bob or practice("bob")[0].split("@", 1)[0]
        assert f"as Bob Smith or {bob_name}" in client.get("/api/announcements").get_json()[0]["body"]
        assert bob.patch("/api/profile", json={"display_name": "Kim"}).status_code == 200
        result = client.get("/api/announcements").get_json()
        assert "as Bob Smith or Kim" in result[0]["body"]
        assert result[1]["body"] == "Alice and Bob wrote {{practice_alice}}."
        assert "{{practice_alice}}" in rows[0]["body"]
        assert alice.patch("/api/profile", json={"display_name": ""}).status_code == 200
        local_name = practice("alice")[0].split("@", 1)[0]
        assert f"as {local_name} or Kim" in client.get("/api/announcements").get_json()[0]["body"]
    finally:
        assert alice.patch("/api/profile", json={"display_name": old_alice}).status_code == 200
        assert bob.patch("/api/profile", json={"display_name": old_bob}).status_code == 200


def test_announcement_migration_failure_is_retried(monkeypatch):
    migrations = website.board.migrations
    calls = []

    def unavailable():
        calls.append(True)
        raise website.psycopg.OperationalError("database unavailable")

    monkeypatch.setattr(migrations, "_announcements_ready", False)
    monkeypatch.setattr(migrations.db, "as_owner", unavailable)
    for _ in range(2):
        with pytest.raises(website.psycopg.OperationalError):
            migrations.ensure_announcement_schema()
    assert len(calls) == 2 and not migrations._announcements_ready


def test_board_needs_sign_in(client):
    assert client.get("/api/board").status_code == 401


def test_wrong_password_is_refused(client):
    answer = client.post("/api/signin", json={"email": practice("alice")[0], "password": "not-her-password"})
    assert answer.status_code == 400


def test_each_user_sees_only_their_own_lists(client):
    sign_in_as(client, "alice")
    alice = {l["name"] for l in client.get("/api/board").get_json()}
    client.post("/api/signout")
    sign_in_as(client, "bob")
    bob = {l["name"] for l in client.get("/api/board").get_json()}
    assert "Homework" in alice and "Homework" not in bob
    assert "Garage band" in bob and "Garage band" not in alice


def test_cannot_touch_someone_elses_task(client):
    sign_in_as(client, "bob")
    bobs_task = client.get("/api/board").get_json()[0]["tasks"][0]["id"]
    client.post("/api/signout")
    sign_in_as(client, "alice")
    assert client.patch(f"/api/tasks/{bobs_task}", json={"done": True}).status_code == 404
    assert client.delete(f"/api/tasks/{bobs_task}").status_code == 404


def test_cannot_add_a_task_to_someone_elses_list(client):
    sign_in_as(client, "bob")
    bobs_list = client.get("/api/board").get_json()[0]["id"]
    client.post("/api/signout")
    sign_in_as(client, "alice")
    assert client.post("/api/tasks", json={"list_id": bobs_list, "title": "Sneaky"}).status_code == 404


def test_sign_up_then_make_a_list_and_a_task(client):
    email = f"test-{uuid.uuid4().hex[:8]}@example.com"
    try:
        assert client.post("/api/signup", json={"email": email, "password": "long-enough-1"}).status_code == 201
        made = client.post("/api/lists", json={"name": "Test list"}).get_json()
        task = client.post("/api/tasks", json={"list_id": made["id"], "title": "Test task", "priority": "high"})
        assert task.status_code == 201 and task.get_json()["details"] == {"priority": "high"}
        done = client.patch(f"/api/tasks/{task.get_json()['id']}", json={"done": True}).get_json()
        assert done["done"] is True
        assert [l["name"] for l in client.get("/api/board").get_json()] == ["Test list"]
        assert client.post("/api/signup", json={"email": email, "password": "long-enough-1"}).status_code == 400
    finally:
        with website.db.as_owner() as conn:  # lists and tasks go with the user (ON DELETE CASCADE)
            conn.execute("DELETE FROM auth.users WHERE email = %s", [email])


def test_slow_query_testing_aid(client):
    assert client.post("/api/slow", json={"seconds": 1}).get_json() == {"slept": 1}
    assert client.post("/api/slow", json={"seconds": 99}).status_code == 400


# --- the Kanban board (database/04_kanban_upgrade.sql) ---------------------------------------------------

@contextmanager
def new_account(client):
    """A fresh user with one list, deleted again at the end (its lists and tasks go with it)."""
    email = f"test-{uuid.uuid4().hex[:8]}@example.com"
    try:
        assert client.post("/api/signup", json={"email": email, "password": "long-enough-1"}).status_code == 201
        yield client.post("/api/lists", json={"name": "Board test"}).get_json()
    finally:
        with website.db.as_owner() as conn:
            conn.execute("DELETE FROM auth.users WHERE email = %s", [email])


def add(client, list_id, title, **extra):
    answer = client.post("/api/tasks", json={"list_id": list_id, "title": title, **extra})
    assert answer.status_code == 201, answer.get_json()
    return answer.get_json()


def patch(client, task_id, **changes):
    return client.patch(f"/api/tasks/{task_id}", json=changes)


def test_board_tasks_have_the_kanban_fields(client):
    sign_in_as(client, "alice")
    task = client.get("/api/board").get_json()[0]["tasks"][0]
    assert {"status", "position", "description", "due_at", "done"} <= task.keys()


def test_new_task_starts_in_to_do_at_the_bottom(client):
    with new_account(client) as made:
        first = add(client, made["id"], "First")
        second = add(client, made["id"], "Second", description="More detail", due_at="2030-01-02T03:04:00Z")
        assert first["status"] == "todo" and first["done"] is False
        assert second["position"] == first["position"] + 1
        assert second["description"] == "More detail"
        # The same moment, written in the database server's time zone.
        assert datetime.fromisoformat(second["due_at"]) == datetime(2030, 1, 2, 3, 4, tzinfo=timezone.utc)


def test_moving_a_card_keeps_done_in_step(client):
    """The trigger: status 'done' sets done, and ticking done moves the card to the Done column."""
    with new_account(client) as made:
        task = add(client, made["id"], "Move me")
        doing = patch(client, task["id"], status="doing").get_json()
        assert (doing["status"], doing["done"]) == ("doing", False)
        done = patch(client, task["id"], status="done").get_json()
        assert (done["status"], done["done"]) == ("done", True)
        back = patch(client, task["id"], done=False).get_json()
        assert (back["status"], back["done"]) == ("todo", False)
        ticked = patch(client, task["id"], done=True).get_json()
        assert ticked["status"] == "done"


def test_a_moved_card_goes_to_the_bottom_of_its_new_column(client):
    with new_account(client) as made:
        a = add(client, made["id"], "A")
        b = add(client, made["id"], "B")
        patch(client, a["id"], status="doing")
        moved = patch(client, b["id"], status="doing").get_json()
        assert moved["position"] == 2


def test_details_priority_and_due_date_can_change(client):
    with new_account(client) as made:
        task = add(client, made["id"], "Details", priority="low")
        changed = patch(client, task["id"], title="Renamed", description="Notes", priority="high",
                        due_at="2031-05-06T07:08:00+02:00").get_json()
        assert changed["title"] == "Renamed" and changed["description"] == "Notes"
        assert changed["details"] == {"priority": "high"}
        assert changed["due_at"] is not None
        cleared = patch(client, task["id"], priority=None, due_at=None).get_json()
        assert cleared["details"] == {} and cleared["due_at"] is None


def test_bad_kanban_values_are_refused(client):
    with new_account(client) as made:
        task = add(client, made["id"], "Check me")
        assert patch(client, task["id"], status="archived").status_code == 400
        assert patch(client, task["id"], priority="urgent").status_code == 400
        assert patch(client, task["id"], description="x" * 2001).status_code == 400
        assert patch(client, task["id"], due_at="2030-01-02T03:04").status_code == 400  # no time zone
        assert patch(client, task["id"], due_at="next Friday").status_code == 400
        assert patch(client, task["id"]).status_code == 400  # nothing to change


def test_cannot_move_someone_elses_card(client):
    sign_in_as(client, "bob")
    bobs_task = client.get("/api/board").get_json()[0]["tasks"][0]["id"]
    client.post("/api/signout")
    sign_in_as(client, "alice")
    assert patch(client, bobs_task, status="doing").status_code == 404
    assert patch(client, bobs_task, description="Sneaky").status_code == 404


# --- profiles: picture, name and email (database/05_profiles.sql) -------------------------------------------

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64  # the PNG signature is what the backend checks


def test_profile_name_can_change(client):
    with new_account(client):
        profile = client.get("/api/profile").get_json()
        assert profile["display_name"] == "" and profile["has_avatar"] is False
        named = client.patch("/api/profile", json={"display_name": "  Test Person  "}).get_json()
        assert named["display_name"] == "Test Person"
        assert client.patch("/api/profile", json={"display_name": "x" * 61}).status_code == 400


def test_profile_picture_upload_show_and_remove(client):
    with new_account(client):
        saved = client.put("/api/profile/avatar", data=PNG, content_type="image/png")
        assert saved.status_code == 200 and saved.get_json()["has_avatar"] is True
        shown = client.get("/api/profile/avatar")
        assert shown.data == PNG and shown.mimetype == "image/png"
        assert shown.headers["X-Content-Type-Options"] == "nosniff"
        assert client.delete("/api/profile/avatar").get_json()["has_avatar"] is False
        assert client.get("/api/profile/avatar").status_code == 404


def test_bad_pictures_are_refused(client):
    with new_account(client):
        assert client.put("/api/profile/avatar", data=b"<svg onload=alert(1)>", content_type="image/svg+xml").status_code == 400
        assert client.put("/api/profile/avatar", data=b"not really a png", content_type="image/png").status_code == 400
        assert client.put("/api/profile/avatar", data=PNG + b"\x00" * (512 * 1024), content_type="image/png").status_code == 400
        assert client.put("/api/profile/avatar", data=b"", content_type="image/png").status_code == 400


def test_profile_needs_sign_in(client):
    assert client.get("/api/profile").status_code == 401
    assert client.put("/api/profile/avatar", data=PNG, content_type="image/png").status_code == 401


def test_email_change_needs_the_password_and_a_free_email(client):
    with new_account(client):
        old = client.get("/api/me").get_json()["user"]["email"]
        new = f"renamed-{uuid.uuid4().hex[:8]}@example.com"
        try:
            wrong = client.post("/api/profile/email", json={"email": new, "password": "not-the-password"})
            assert wrong.status_code == 400
            taken = client.post("/api/profile/email", json={"email": practice("alice")[0], "password": "long-enough-1"})
            assert taken.status_code == 400
            assert client.post("/api/profile/email", json={"email": "not-an-email", "password": "long-enough-1"}).status_code == 400
            changed = client.post("/api/profile/email", json={"email": new.upper(), "password": "long-enough-1"})
            assert changed.status_code == 200 and changed.get_json()["email"] == new
            assert client.get("/api/me").get_json()["user"]["email"] == new
            client.post("/api/signout")
            assert client.post("/api/signin", json={"email": old, "password": "long-enough-1"}).status_code == 400
            sign_in(client, new, "long-enough-1")
        finally:
            with website.db.as_owner() as conn:  # new_account deletes by the old email, so remove this one here
                conn.execute("DELETE FROM auth.users WHERE email = %s", [new])


def test_practice_hint_follows_an_email_change(client):
    """The sign-in page's practice hint reads the current emails, so it updates when Alice changes hers."""
    before, password = practice("alice")  # whatever Alice's password is now (the hint shows it)
    sign_in(client, before, password)
    assert {"email": before, "password": password} in client.get("/api/practice-users").get_json()
    new = f"alice-{uuid.uuid4().hex[:6]}@example.com"
    try:
        assert client.post("/api/profile/email", json={"email": new, "password": password}).status_code == 200
        hint = client.get("/api/practice-users").get_json()
        assert {"email": new, "password": password} in hint
        assert all(u["email"] != before for u in hint)
    finally:
        with website.db.as_owner() as conn:  # put Alice's email back as it was
            conn.execute("UPDATE auth.users SET email = %s WHERE email = %s", [before, new])


def test_password_change_needs_the_current_one(client):
    with new_account(client):
        email = client.get("/api/me").get_json()["user"]["email"]
        change = lambda **d: client.post("/api/profile/password", json=d)
        assert change(current_password="wrong-one-1", new_password="brand-new-pass", new_password_again="brand-new-pass").status_code == 400
        assert change(current_password="long-enough-1", new_password="brand-new-pass", new_password_again="different-pass").status_code == 400
        assert change(current_password="long-enough-1", new_password="short", new_password_again="short").status_code == 400
        assert change(current_password="long-enough-1", new_password="long-enough-1", new_password_again="long-enough-1").status_code == 400
        assert change(current_password="long-enough-1", new_password="é" * 40, new_password_again="é" * 40).status_code == 400  # 80 bytes
        ok = change(current_password="long-enough-1", new_password="brand-new-pass", new_password_again="brand-new-pass")
        assert ok.status_code == 200
        client.post("/api/signout")
        assert client.post("/api/signin", json={"email": email, "password": "long-enough-1"}).status_code == 400
        sign_in(client, email, "brand-new-pass")
        with website.db.as_owner() as conn:  # stored as a bcrypt hash, never as typed
            stored = conn.execute("SELECT encrypted_password FROM auth.users WHERE email = %s", [email]).fetchone()
        assert stored["encrypted_password"].startswith("$2") and "brand-new-pass" not in stored["encrypted_password"]


def _hint_for(client, email):
    return next(u for u in client.get("/api/practice-users").get_json() if u["email"] == email)["password"]


def _reset_outside_the_website(email, password):
    """What an administrator's password reset does: a new hash, and the website isn't told."""
    with website.db.as_owner() as conn:
        conn.execute("UPDATE auth.users SET encrypted_password = extensions.crypt(%s, extensions.gen_salt('bf')) "
                     "WHERE email = %s", [password, email])


def test_practice_hint_shows_a_password_changed_on_the_website(client):
    email, old = practice("bob")
    sign_in(client, email, old)
    try:
        assert client.post("/api/profile/password", json={
            "current_password": old, "new_password": "bob-changed-1", "new_password_again": "bob-changed-1",
        }).status_code == 200
        assert _hint_for(client, email) == "bob-changed-1"
        assert client.post("/api/profile/password", json={
            "current_password": "bob-changed-1", "new_password": "bob-practice", "new_password_again": "bob-practice",
        }).status_code == 200
        assert _hint_for(client, email) == "bob-practice"
        with website.db.as_owner() as conn:  # the seed's password needs no saved copy
            assert conn.execute("SELECT raw_user_meta_data ? 'practice_password' AS saved FROM auth.users "
                                "WHERE email = %s", [email]).fetchone()["saved"] is False
    finally:
        _reset_outside_the_website(email, old)
        sign_in(client, email, old)


def test_practice_hint_after_a_reset_elsewhere(client):
    email, old = practice("bob")
    try:
        _reset_outside_the_website(email, "bob-reset-1")
        assert _hint_for(client, email) is None  # nobody can read a hash back
        sign_in(client, email, "bob-reset-1")  # the first sign-in with it lets the hint show it
        assert _hint_for(client, email) == "bob-reset-1"
    finally:
        _reset_outside_the_website(email, old)
        sign_in(client, email, old)
    assert _hint_for(client, email) == old


def test_a_normal_accounts_password_is_never_saved(client):
    email = f"test-{uuid.uuid4().hex[:8]}@example.com"
    try:
        assert client.post("/api/signup", json={"email": email, "password": "long-enough-1"}).status_code == 201
        assert client.post("/api/profile/password", json={
            "current_password": "long-enough-1", "new_password": "brand-new-pw", "new_password_again": "brand-new-pw",
        }).status_code == 200
        sign_in(client, email, "brand-new-pw")
        with website.db.as_owner() as conn:
            meta = conn.execute("SELECT raw_user_meta_data::text AS m FROM auth.users WHERE email = %s",
                                [email]).fetchone()["m"]
        assert "brand-new-pw" not in meta and "long-enough-1" not in meta
    finally:
        with website.db.as_owner() as conn:
            conn.execute("DELETE FROM auth.users WHERE email = %s", [email])


# --- drawn pictures (database/06_avatar_presets.sql) and the public site (TASKBOARD_ONLINE=1) ---------------

def test_any_account_can_use_a_drawn_picture(client):
    with new_account(client):
        chosen = client.put("/api/profile/avatar-preset", json={"preset": "fox"}).get_json()
        assert chosen["avatar_preset"] == "fox" and chosen["has_avatar"] is False and chosen["practice"] is False
        assert client.put("/api/profile/avatar-preset", json={"preset": "../app"}).status_code == 400
        uploaded = client.put("/api/profile/avatar", data=PNG, content_type="image/png").get_json()
        assert uploaded["has_avatar"] is True and uploaded["avatar_preset"] is None  # one picture at a time
        assert client.delete("/api/profile/avatar").get_json()["avatar_preset"] is None


def test_practice_accounts_only_get_drawn_pictures(client):
    sign_in_as(client, "bob")
    before = client.get("/api/profile").get_json()
    assert before["practice"] is True
    try:
        refused = client.put("/api/profile/avatar", data=PNG, content_type="image/png")
        assert refused.status_code == 403 and "drawn" in refused.get_json()["error"]
        assert client.put("/api/profile/avatar-preset", json={"preset": "owl"}).get_json()["avatar_preset"] == "owl"
    finally:
        with website.db.as_owner() as conn:  # put Bob's picture back as it was
            conn.execute("UPDATE public.profiles p SET avatar_preset = %s FROM auth.users u "
                         "WHERE u.id = p.user_id AND u.raw_user_meta_data->>'practice' = 'bob'",
                         [before["avatar_preset"]])


@pytest.mark.parametrize("practice_name", ["alice", "bob"])
def test_public_practice_accounts_can_change_details_but_not_upload_pictures(client, monkeypatch, practice_name):
    monkeypatch.setenv("TASKBOARD_ONLINE", "1")
    assert client.get("/api/health").get_json()["online"] is True
    assert client.post("/api/slow", json={"seconds": 1}).status_code == 403
    email, password = practice(practice_name)
    sign_in(client, email, password)
    profile = client.get("/api/profile").get_json()
    with client.session_transaction() as session:
        user_id = session["user_id"]
    with website.db.as_owner() as conn:
        original = conn.execute("SELECT email, encrypted_password, raw_user_meta_data::text AS metadata "
                                "FROM auth.users WHERE id = %s", [user_id]).fetchone()
    new_email = f"practice-{uuid.uuid4().hex[:8]}@example.com"
    new_password = "practice-test-1234"
    try:
        assert profile["practice"] is True and profile["locked"] is False
        assert client.patch("/api/profile", json={"display_name": "example.com"}).status_code == 400
        assert client.patch("/api/profile", json={"display_name": "Test Person"}).status_code == 200
        assert any("Test Person" in a["body"] for a in client.get("/api/announcements").get_json())
        assert client.post("/api/profile/email", json={"email": new_email, "password": "wrong"}).status_code == 400
        changed = client.post("/api/profile/email", json={"email": new_email, "password": password})
        assert changed.status_code == 200 and changed.get_json()["email"] == new_email
        assert client.post("/api/profile/password", json={
            "current_password": password, "new_password": "example.com", "new_password_again": "example.com",
        }).status_code == 400
        assert client.post("/api/profile/password", json={
            "current_password": password, "new_password": new_password, "new_password_again": new_password,
        }).status_code == 200
        assert {"email": new_email, "password": new_password} in client.get("/api/practice-users").get_json()
        client.post("/api/signout")
        sign_in(client, new_email, new_password)
        assert client.put("/api/profile/avatar", data=PNG, content_type="image/png").status_code == 403
    finally:
        with website.db.as_owner() as conn:
            conn.execute("UPDATE auth.users SET email = %s, encrypted_password = %s, raw_user_meta_data = %s::jsonb "
                         "WHERE id = %s", [original["email"], original["encrypted_password"], original["metadata"], user_id])
            conn.execute("UPDATE public.profiles SET display_name = %s WHERE user_id = %s",
                         [profile["display_name"], user_id])


def test_account_limit(client):
    with website.db.as_owner() as conn:
        count = conn.execute("SELECT count(*) AS n FROM auth.users").fetchone()["n"]
    with pytest.raises(website.auth.AuthError, match="as many accounts"):
        website.auth.sign_up(f"test-{uuid.uuid4().hex[:8]}@example.com", "long-enough-1", max_accounts=count)


def test_security_headers(client):
    page = client.get("/")
    assert page.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in page.headers["Content-Security-Policy"]
    assert f"connect-src 'self' {website.HOME};" in page.headers["Content-Security-Policy"]  # copies can report
    assert "camera=()" in page.headers["Permissions-Policy"]
    assert page.headers["Cross-Origin-Opener-Policy"] == "same-origin"
    assert "Strict-Transport-Security" not in page.headers  # on your computer the site is plain HTTP
    assert client.get("/avatars/fox.svg").status_code == 200


def test_https_only_online(client, monkeypatch):
    monkeypatch.setenv("TASKBOARD_ONLINE", "1")
    assert client.get("/api/health").headers["Strict-Transport-Security"].startswith("max-age=63072000")


# --- copies of the website report where they run (backend/copies.py, database/14_copy_sightings.sql) ----------

@contextmanager
def copy_at():
    """A made-up address for a copy of the website; its row is deleted again at the end."""
    origin = f"https://copy-{uuid.uuid4().hex[:12]}.example.com"
    try:
        yield origin
    finally:
        with website.db.as_owner() as conn:
            conn.execute("DELETE FROM public.copy_sightings WHERE origin = %s", [origin])


def report_copy(client, origin, body):
    """What navigator.sendBeacon sends from a copy: its page's address as plain text, with the browser's Origin."""
    headers = {"Origin": origin} if origin else {}
    return client.post("/api/ping", data=body, headers=headers, content_type="text/plain;charset=UTF-8")


def sighting(origin):
    with website.db.as_owner() as conn:
        return conn.execute("SELECT page, hits FROM public.copy_sightings WHERE origin = %s", [origin]).fetchone()


def test_a_copy_reports_where_it_runs(client):
    with copy_at() as origin:
        answer = report_copy(client, origin, f"{origin}/")
        assert answer.status_code == 204 and answer.data == b""
        assert sighting(origin) == {"page": "/", "hits": 1}
        assert report_copy(client, origin, f"{origin}/board?q=1#top").status_code == 204
        assert sighting(origin) == {"page": "/board", "hits": 2}  # the latest page, without its query
        assert report_copy(client, origin, "https://somewhere-else.example/").status_code == 204
        assert sighting(origin) == {"page": "/board", "hits": 3}  # a page at another address isn't kept


def test_reports_without_a_real_address_are_ignored(client, monkeypatch):
    def never(*_args, **_kwargs):
        raise AssertionError("nothing may reach the database")

    monkeypatch.setattr(website.copies.db, "as_role", never)
    for origin in (None, "null", "file://", "https://copy.example.com/board", "javascript:alert(1)",
                   "https://user@copy.example.com", "https://" + "a" * 200 + ".example"):
        assert report_copy(client, origin, "https://copy.example.com/").status_code == 204
    assert report_copy(client, "https://copy.example.com", "x" * 1001).status_code == 204  # too long to read


def test_copy_reports_are_private(client):
    with copy_at() as origin:
        assert report_copy(client, origin, f"{origin}/").status_code == 204  # also applies the migration
    with website.db.as_owner() as conn:
        rights = conn.execute(
            "SELECT has_table_privilege('anon', 'public.copy_sightings', 'SELECT') AS anon_reads, "
            "has_table_privilege('authenticated', 'public.copy_sightings', 'SELECT') AS members_read, "
            "has_function_privilege('authenticated', 'public.record_copy_sighting(text, text)', 'EXECUTE') "
            "AS members_report"
        ).fetchone()
    assert rights == {"anon_reads": False, "members_read": False, "members_report": False}


def test_made_up_reports_cannot_fill_the_database(client):
    with copy_at() as known:
        assert report_copy(client, known, f"{known}/").status_code == 204
        with website.db.as_owner() as conn:
            with conn.transaction(force_rollback=True):
                conn.execute("INSERT INTO public.copy_sightings (origin) SELECT 'https://filler-' || n || '.example' "
                             "FROM generate_series(1, 1000) AS n ON CONFLICT DO NOTHING")
                conn.execute("SELECT public.record_copy_sighting('https://one-too-many.example', '/')")
                conn.execute("SELECT public.record_copy_sighting(%s, '/')", [known])
                found = {row["origin"]: row["hits"] for row in conn.execute(
                    "SELECT origin, hits FROM public.copy_sightings WHERE origin IN (%s, 'https://one-too-many.example')",
                    [known],
                ).fetchall()}
                assert found == {known: 2}  # full: no new address, but a known one keeps counting


# --- the practice accounts' chat (database/07_chat.sql, backend/chat.py) ----------------------------------

@contextmanager
def chat_cleanup():
    """Remember the newest message id before the test, and delete every message the test added afterwards."""
    with website.db.as_owner() as conn:
        before = conn.execute("SELECT coalesce(max(id), 0) AS n FROM public.chat_messages").fetchone()["n"]
    try:
        yield
    finally:
        with website.db.as_owner() as conn:
            conn.execute(
                "DELETE FROM public.chat_identities i WHERE EXISTS "
                "(SELECT 1 FROM public.chat_messages m WHERE m.user_id = i.user_id AND m.sender = i.sender "
                "AND m.id > %s AND m.nickname LIKE 'Test %%')", [before],
            )
            conn.execute("DELETE FROM public.chat_messages WHERE id > %s AND nickname LIKE 'Test %%'", [before])


def say_in_chat(client, body, nickname="Test Sam"):
    return client.post("/api/chat", json={"nickname": nickname, "body": body})


def test_chat_is_shared_by_everyone_in_the_same_practice_account():
    first, second, bob = (website.app.test_client() for _ in range(3))
    with chat_cleanup():
        sign_in_as(first, "alice")
        sign_in_as(second, "alice")  # a second visitor, signed in as Alice at the same time
        sign_in_as(bob, "bob")
        sent = say_in_chat(first, "Hello from the first tab")
        assert sent.status_code == 201, sent.get_json()
        message = sent.get_json()
        assert message["mine"] is True and message["nickname"].startswith("Test Sam")
        assert len(message["nickname"]) == len("Test Sam") + 4

        seen = second.get("/api/chat").get_json()
        assert seen["room"] == "alice"
        mine = [m for m in seen["messages"] if m["id"] == message["id"]]
        assert mine and mine[0]["mine"] is False and "sender" not in mine[0]  # nobody sees another's sender id
        assert second.get(f"/api/chat?after={message['id']}").get_json()["messages"] == []

        # Bob's room is another room: RLS hides Alice's messages from it
        assert all(m["id"] != message["id"] for m in bob.get("/api/chat").get_json()["messages"])


def test_chat_requires_sign_in(client):
    assert client.get("/api/chat").status_code == 401
    assert say_in_chat(client, "Anyone here?").status_code == 401
    assert client.post("/api/chat/presence", json={"nickname": "", "idle_seconds": 0}).status_code == 401


def test_members_chat_is_shared_and_isolated_from_practice_rooms():
    first, second, alice, bob = (website.app.test_client() for _ in range(4))
    with new_account(first), new_account(second):
        assert first.get("/api/chat").get_json()["room"] == "members"
        with chat_cleanup():
            sign_in_as(alice, "alice")
            sign_in_as(bob, "bob")
            own = first.post("/api/chat/presence", json={"nickname": "Test Member", "idle_seconds": 0}).get_json()
            other = second.post("/api/chat/presence", json={"nickname": "Test Member", "idle_seconds": 0}).get_json()
            own_name = next(v["nickname"] for v in own["visitors"] if v["mine"])
            other_name = next(v["nickname"] for v in other["visitors"] if v["mine"])
            assert own_name != other_name and other["online_count"] >= 2
            assert any(v["nickname"] == own_name and not v["mine"] for v in other["visitors"])
            sent = say_in_chat(first, "Hello members", nickname="Test Member")
            assert sent.status_code == 201, sent.get_json()
            message = sent.get_json()
            seen = second.get("/api/chat").get_json()
            assert seen["room"] == "members"
            assert any(m["id"] == message["id"] and not m["mine"] and m["nickname"] == own_name
                       for m in seen["messages"])
            assert all(m["id"] != message["id"] for m in alice.get("/api/chat").get_json()["messages"])
            assert all(m["id"] != message["id"] for m in bob.get("/api/chat").get_json()["messages"])
            practice_message = say_in_chat(alice, "Practice only").get_json()
            assert all(m["id"] != practice_message["id"] for m in second.get("/api/chat").get_json()["messages"])
            assert first.get("/api/board").get_json()[0]["id"] != second.get("/api/board").get_json()[0]["id"]

            with first.session_transaction() as session:
                first_id = session["user_id"]
            with second.session_transaction() as session:
                second_id = session["user_id"]
            with website.db.as_role("authenticated", first_id) as conn:
                assert conn.execute("DELETE FROM public.chat_messages WHERE id = %s RETURNING id",
                                    [message["id"]]).fetchall() == []
                assert conn.execute("UPDATE public.chat_presence SET nickname = 'Changed' "
                                    "WHERE user_id = %s RETURNING sender", [second_id]).fetchall() == []
                assert conn.execute("DELETE FROM public.chat_presence WHERE user_id = %s RETURNING sender",
                                    [second_id]).fetchall() == []
            with pytest.raises(website.psycopg.errors.InsufficientPrivilege):
                with website.db.as_role("authenticated", first_id) as conn:
                    conn.execute("INSERT INTO public.chat_messages (nickname, body, sender, room_key) "
                                 "VALUES ('Test', 'wrong room', 'test-sender', 'alice')")


def test_member_message_retention_cannot_trim_a_practice_room():
    member = website.app.test_client()
    with new_account(member):
        assert member.get("/api/chat").status_code == 200
        with member.session_transaction() as session:
            member_id = session["user_id"]
        marker = f"retention-{uuid.uuid4().hex[:16]}"
        try:
            with website.db.as_owner() as conn:
                alice_id = conn.execute("SELECT id FROM auth.users WHERE raw_user_meta_data->>'practice' = 'alice'").fetchone()["id"]
                for user_id, room in ((member_id, "members"), (alice_id, "alice")):
                    conn.execute(
                        "INSERT INTO public.chat_messages (user_id, sender, nickname, body, room_key) "
                        "SELECT %s, %s, 'Test', %s, %s FROM generate_series(1, 101)",
                        [user_id, marker, marker, room],
                    )
            with website.db.as_role("authenticated", member_id) as conn:
                conn.execute("SELECT public.chat_trim_messages()")
            with website.db.as_owner() as conn:
                counts = {row["room_key"]: row["n"] for row in conn.execute(
                    "SELECT room_key, count(*) AS n FROM public.chat_messages WHERE sender = %s GROUP BY room_key",
                    [marker],
                ).fetchall()}
            assert counts == {"members": 100, "alice": 101}
        finally:
            with website.db.as_owner() as conn:
                conn.execute("DELETE FROM public.chat_messages WHERE sender = %s", [marker])


# --- resetting the members' room (database/13_chat_reset.sql) ---------------------------------------------------
# These tests run against a real database that may be the live one, so a reset is NEVER committed: it runs inside a
# transaction or savepoint that is always rolled back, and the members' room keeps its real messages.

class RolledBack(Exception):
    """Raised on purpose to roll a transaction back."""


@contextmanager
def chat_markers(member_id=None):
    """Two marked messages in Alice's room and, given a member, two in the members' room; deleted again at the end."""
    marker = f"reset-{uuid.uuid4().hex[:16]}"
    with website.db.as_owner() as conn:
        alice_id = conn.execute("SELECT id FROM auth.users WHERE raw_user_meta_data->>'practice' = 'alice'").fetchone()["id"]
        rooms = ((member_id, "members"), (alice_id, "alice")) if member_id else ((alice_id, "alice"),)
        for user_id, room in rooms:
            conn.execute("INSERT INTO public.chat_messages (user_id, sender, nickname, body, room_key) "
                         "SELECT %s, %s, 'Test', %s, %s FROM generate_series(1, 2)", [user_id, marker, marker, room])
    try:
        yield marker
    finally:
        with website.db.as_owner() as conn:
            conn.execute("DELETE FROM public.chat_messages WHERE sender = %s", [marker])


def marker_counts(conn, marker) -> dict:
    return {row["room_key"]: row["n"] for row in conn.execute(
        "SELECT room_key, count(*) AS n FROM public.chat_messages WHERE sender = %s GROUP BY room_key", [marker],
    ).fetchall()}


def member_id_of(client) -> str:
    with client.session_transaction() as session:
        return session["user_id"]


def test_member_reset_empties_only_the_members_room():
    member = website.app.test_client()
    with new_account(member):
        answer = member.get("/api/chat").get_json()  # also applies the chat migrations
        assert answer["room"] == "members" and "reset_at" in answer
        member_id = member_id_of(member)
        with chat_markers(member_id) as marker:
            with pytest.raises(RolledBack):
                with website.db.as_role("authenticated", member_id) as conn:
                    removed = conn.execute("SELECT public.chat_reset_room() AS n").fetchone()["n"]
                    assert removed >= 2
                    assert conn.execute("SELECT reset_at FROM public.chat_resets").fetchone() is not None
                    assert conn.execute("SELECT count(*) AS n FROM public.chat_messages").fetchone()["n"] == 0
                    conn.execute("RESET ROLE")  # back to the owner, who sees every room
                    assert marker_counts(conn, marker) == {"alice": 2}
                    by = conn.execute("SELECT reset_by FROM public.chat_resets WHERE room_key = 'members'").fetchone()
                    assert str(by["reset_by"]) == member_id
                    raise RolledBack
            with website.db.as_owner() as conn:
                assert marker_counts(conn, marker) == {"members": 2, "alice": 2}  # nothing was committed
                assert not conn.execute(
                    "SELECT has_column_privilege('authenticated', 'public.chat_resets', 'reset_by', 'SELECT') AS ok"
                ).fetchone()["ok"]


def test_member_reset_route_answers_with_the_count(monkeypatch):
    real_as_role = website.db.as_role

    @contextmanager
    def never_committed(role, user_id=None):
        with real_as_role(role, user_id) as conn:
            with conn.transaction(force_rollback=True):  # a savepoint that is always rolled back
                yield conn

    member = website.app.test_client()
    with new_account(member):
        assert member.get("/api/chat").status_code == 200
        with chat_markers(member_id_of(member)) as marker:
            monkeypatch.setattr(website.db, "as_role", never_committed)
            answer = member.delete("/api/chat")
            monkeypatch.setattr(website.db, "as_role", real_as_role)
            assert answer.status_code == 200, answer.get_json()
            body = answer.get_json()
            assert body["room"] == "members" and body["removed"] >= 2 and body["reset_at"]
            with website.db.as_owner() as conn:
                assert marker_counts(conn, marker) == {"members": 2, "alice": 2}


def test_practice_rooms_and_visitors_cannot_reset(client):
    assert client.delete("/api/chat").status_code == 401
    sign_in_as(client, "alice")
    assert client.get("/api/chat").status_code == 200  # applies the chat migrations
    alice_id = member_id_of(client)
    with chat_markers() as marker:
        refused = client.delete("/api/chat")
        assert refused.status_code == 403 and "registered accounts" in refused.get_json()["error"]
        with pytest.raises(website.psycopg.errors.InsufficientPrivilege):  # the database refuses too
            with website.db.as_role("authenticated", alice_id) as conn:
                conn.execute("SELECT public.chat_reset_room()")
        with website.db.as_owner() as conn:
            assert marker_counts(conn, marker) == {"alice": 2}


def test_chat_migrations_are_recorded_and_private(client):
    sign_in_as(client, "alice")
    response = client.get("/api/chat")
    assert response.status_code == 200, response.get_json()
    with website.db.as_owner() as conn:
        applied = {row["name"] for row in conn.execute(
            "SELECT name FROM public.taskboard_migrations"
        ).fetchall()}
        assert set(website.chat.migrations.CHAT_MIGRATIONS) <= applied
        privileges = conn.execute(
            "SELECT has_table_privilege('anon', 'public.taskboard_migrations', 'SELECT') AS anon, "
            "has_table_privilege('authenticated', 'public.taskboard_migrations', 'SELECT') AS authenticated"
        ).fetchone()
        assert not privileges["anon"] and not privileges["authenticated"]


def test_chat_migration_failure_is_retried(monkeypatch):
    migrations = website.chat.migrations
    calls = []

    def unavailable():
        calls.append(True)
        raise website.psycopg.OperationalError("database unavailable")

    monkeypatch.setattr(migrations, "_chat_ready", False)
    monkeypatch.setattr(migrations.db, "as_owner", unavailable)
    for _ in range(2):
        with pytest.raises(website.psycopg.OperationalError):
            migrations.ensure_chat_schema()
    assert len(calls) == 2 and not migrations._chat_ready


def test_chat_refuses_links_bad_words_long_and_fast_messages(client):
    with chat_cleanup():
        sign_in_as(client, "alice")
        for body in ("see example.com", "https://x.y", "mail me at a@b.co", "what the f u c k", "sh1t happens",
                     "x" * 301, "   "):
            assert say_in_chat(client, body).status_code == 400, body
        assert say_in_chat(client, "fine", nickname="b!tch").status_code == 400
        assert say_in_chat(client, "fine", nickname="").status_code == 400
        sent = say_in_chat(client, "A friendly hello\n\n  on two   lines ")
        assert sent.status_code == 201 and sent.get_json()["body"] == "A friendly hello\non two lines"
        too_soon = say_in_chat(client, "And again straight away")
        assert too_soon.status_code == 400 and "3 seconds" in too_soon.get_json()["error"]


def test_chat_presence_tracks_visitors_and_keeps_rooms_separate():
    first, second, bob = (website.app.test_client() for _ in range(3))
    senders = []
    try:
        for client, name in ((first, "alice"), (second, "alice"), (bob, "bob")):
            sign_in_as(client, name)
            with client.session_transaction() as session:
                senders.append(session["chat_sender"])

        assert first.post("/api/chat/presence", json={"nickname": "Test First", "idle_seconds": 0}).status_code == 200
        before_afk = second.post("/api/chat/presence", json={"nickname": "Test Second", "idle_seconds": 299})
        assert next(v for v in before_afk.get_json()["visitors"] if v["mine"])["status"] == "online"
        response = second.post("/api/chat/presence", json={"nickname": "Test Second", "idle_seconds": 300})
        assert response.status_code == 200, response.get_json()
        answer = response.get_json()
        visitors = answer["visitors"]
        first_visitor = next(v for v in visitors if v["nickname"].startswith("Test First"))
        second_visitor = next(v for v in visitors if v["nickname"].startswith("Test Second"))
        assert first_visitor["status"] == "online" and first_visitor["mine"] is False
        assert second_visitor["status"] == "afk" and second_visitor["mine"] is True
        assert answer["online_count"] == sum(v["status"] != "offline" for v in answer["visitors"])
        assert answer["online_count"] >= 2
        other = bob.post("/api/chat/presence", json={"nickname": "Test Bob", "idle_seconds": 0}).get_json()
        assert all(not v["nickname"].startswith(("Test First", "Test Second")) for v in other["visitors"])

        with website.db.as_owner() as conn:
            conn.execute("UPDATE public.chat_presence SET last_seen = now() - interval '91 seconds' "
                         "WHERE sender = %s", [senders[0]])
        answer = second.post("/api/chat/presence", json={"nickname": "Test Second", "idle_seconds": 0}).get_json()
        assert next(v for v in answer["visitors"] if v["nickname"].startswith("Test First"))["status"] == "offline"
        assert next(v for v in answer["visitors"] if v["nickname"].startswith("Test Second"))["status"] == "online"

        with website.db.as_owner() as conn:
            conn.execute("UPDATE public.chat_presence SET last_seen = now() - interval '989 seconds' "
                         "WHERE sender = %s", [senders[0]])
        answer = second.post("/api/chat/presence", json={"nickname": "Test Second", "idle_seconds": 0}).get_json()
        assert next(v for v in answer["visitors"] if v["nickname"].startswith("Test First"))["status"] == "offline"
        with website.db.as_owner() as conn:
            conn.execute("UPDATE public.chat_presence SET last_seen = now() - interval '991 seconds' "
                         "WHERE sender = %s", [senders[0]])
        answer = second.post("/api/chat/presence", json={"nickname": "Test Second", "idle_seconds": 0}).get_json()
        assert all(not v["nickname"].startswith("Test First") for v in answer["visitors"])
    finally:
        if senders:
            with website.db.as_owner() as conn:
                conn.execute("DELETE FROM public.chat_presence WHERE sender = ANY(%s)", [senders])
                conn.execute("DELETE FROM public.chat_identities WHERE sender = ANY(%s)", [senders])


def test_chat_presence_rejects_invalid_input(client):
    assert client.post("/api/chat/presence", json={"nickname": "", "idle_seconds": 0}).status_code == 401
    with new_account(client):
        assert client.post("/api/chat/presence", json={"nickname": "", "idle_seconds": -1}).status_code == 400
    sign_in_as(client, "alice")
    for idle in (-1, 86401, True, "0", None):
        assert client.post("/api/chat/presence", json={"nickname": "", "idle_seconds": idle}).status_code == 400
    assert client.post("/api/chat/presence", json={"nickname": "b!tch", "idle_seconds": 0}).status_code == 400


def test_chat_suffix_collision_and_simultaneous_visitors(monkeypatch):
    first, second, bob = (website.app.test_client() for _ in range(3))
    senders = []
    try:
        for client, room in ((first, "alice"), (second, "alice"), (bob, "bob")):
            sign_in_as(client, room)
            with client.session_transaction() as session:
                senders.append(session["chat_sender"])
        letters = iter("aaaaaa" + "aaaabb" + "bbbbcc" + "aaaa99" + "ccccdd")
        monkeypatch.setattr(website.chat.secrets, "choice", lambda _alphabet: next(letters))
        one = first.post("/api/chat/presence", json={"nickname": "Kim", "idle_seconds": 0}).get_json()
        two = second.post("/api/chat/presence", json={"nickname": "Kim", "idle_seconds": 0}).get_json()
        assert next(v for v in one["visitors"] if v["mine"])["nickname"] == "Kimaaaa"
        assert next(v for v in two["visitors"] if v["mine"])["nickname"] == "Kimbbbb"
        assert len({v["nickname"] for v in two["visitors"] if v["nickname"].startswith("Kim")}) == 2
        other = bob.post("/api/chat/presence", json={"nickname": "Kim", "idle_seconds": 0}).get_json()
        assert next(v for v in other["visitors"] if v["mine"])["nickname"] == "Kimcccc"
    finally:
        if senders:
            with website.db.as_owner() as conn:
                conn.execute("DELETE FROM public.chat_presence WHERE sender = ANY(%s)", [senders])
                conn.execute("DELETE FROM public.chat_identities WHERE sender = ANY(%s)", [senders])


def test_chat_suffixes_are_unique_when_visitors_join_together():
    clients = [website.app.test_client(), website.app.test_client()]
    senders = []
    try:
        for client in clients:
            sign_in_as(client, "alice")
            with client.session_transaction() as session:
                senders.append(session["chat_sender"])
        barrier = threading.Barrier(2)

        def join(client):
            barrier.wait(timeout=10)
            return client.post("/api/chat/presence", json={"nickname": "Kim", "idle_seconds": 0}).get_json()

        with ThreadPoolExecutor(max_workers=2) as executor:
            answers = list(executor.map(join, clients))
        names = [next(v["nickname"] for v in answer["visitors"] if v["mine"]) for answer in answers]
        assert len(set(names)) == 2
    finally:
        if senders:
            with website.db.as_owner() as conn:
                conn.execute("DELETE FROM public.chat_presence WHERE sender = ANY(%s)", [senders])
                conn.execute("DELETE FROM public.chat_identities WHERE sender = ANY(%s)", [senders])


def test_chat_suffix_length_changes_at_fifty_and_applies_to_messages():
    first, second = (website.app.test_client() for _ in range(2))
    senders = []
    try:
        with chat_cleanup():
            for client in (first, second):
                sign_in_as(client, "alice")
                with client.session_transaction() as session:
                    senders.append(session["chat_sender"])
                    alice_id = session["user_id"]
                client.post("/api/chat/presence", json={"nickname": "Kim", "idle_seconds": 0})
            message = say_in_chat(first, "Hello \U0001f600", nickname="Test Kim").get_json()
            assert message["body"] == "Hello \U0001f600"
            synthetic = [uuid.uuid4().hex[:16] for _ in range(48)]
            senders.extend(synthetic)
            with website.db.as_owner() as conn:
                for sender in synthetic[:47]:
                    conn.execute("INSERT INTO public.chat_presence (user_id, sender, nickname, room_key) "
                                 "VALUES (%s, %s, %s, %s)", [alice_id, sender, "Visitor", "alice"])
            at_49 = second.post("/api/chat/presence", json={"nickname": "Kim", "idle_seconds": 0}).get_json()
            assert at_49["online_count"] == 49 and at_49["suffix_length"] == 4
            with website.db.as_owner() as conn:
                conn.execute("INSERT INTO public.chat_presence (user_id, sender, nickname, room_key) "
                             "VALUES (%s, %s, %s, %s)", [alice_id, synthetic[-1], "Visitor", "alice"])
            at_50 = second.post("/api/chat/presence", json={"nickname": "Kim", "idle_seconds": 0}).get_json()
            assert at_50["online_count"] == 50 and at_50["suffix_length"] == 6
            assert all(len(v["nickname"].removeprefix("Visitor")) == 6
                       for v in at_50["visitors"] if v["nickname"].startswith("Visitor"))
            history = second.get("/api/chat").get_json()
            saved = next(m for m in history["messages"] if m["id"] == message["id"])
            assert saved["nickname"].startswith(message["nickname"]) and len(saved["nickname"]) == len("Test Kim") + 6
            with website.db.as_owner() as conn:
                conn.execute("DELETE FROM public.chat_presence WHERE sender = %s", [synthetic[-1]])
            assert second.post("/api/chat/presence", json={"nickname": "Kim", "idle_seconds": 0}).get_json()["suffix_length"] == 4
    finally:
        if senders:
            with website.db.as_owner() as conn:
                conn.execute("DELETE FROM public.chat_presence WHERE sender = ANY(%s)", [senders])
                conn.execute("DELETE FROM public.chat_identities WHERE sender = ANY(%s)", [senders])


# --- forgot your password (backend/password_reset.py) -------------------------------------------------------

def _email_then_sign_out(client):
    email = client.get("/api/me").get_json()["user"]["email"]
    client.post("/api/signout")
    return email


def test_password_reset_works_only_on_a_computer_that_signed_in_before(client):
    with new_account(client):  # signing up here makes this test client a computer the account knows
        email = _email_then_sign_out(client)
        stranger = website.app.test_client()
        refused = stranger.post("/api/password-reset", json={"email": email})
        assert refused.status_code == 400
        # The same answer for an email that has no account, so nobody can probe for accounts.
        assert stranger.post("/api/password-reset", json={"email": "nobody-here@example.com"}).get_json() == refused.get_json()
        stranger.set_cookie("taskboard_device", "forged-value")
        assert stranger.post("/api/password-reset", json={"email": email}).status_code == 400

        started = client.post("/api/password-reset", json={"email": email}).get_json()
        code = started["code"]
        assert started["active"] and len(code) == 6 and code.isdigit() and started["email"] == email
        assert client.get("/api/password-reset").get_json()["code"] == code  # shown again after a reload
        assert stranger.get("/api/password-reset").get_json() == {"active": False}  # never on another computer
        assert stranger.post("/api/password-reset/verify", json={"email": email, "code": code}).status_code == 400
        assert stranger.post("/api/password-reset/finish", json={
            "new_password": "stolen-pass-1", "new_password_again": "stolen-pass-1"}).status_code == 400

        new = {"new_password": "a-new-password-1", "new_password_again": "a-new-password-1"}
        assert client.post("/api/password-reset/finish", json=new).status_code == 400  # code not typed yet
        wrong = "000000" if code != "000000" else "111111"
        assert client.post("/api/password-reset/verify", json={"email": email, "code": wrong}).status_code == 400
        assert client.post("/api/password-reset/verify", json={"email": "other@example.com", "code": code}).status_code == 400
        verified = client.post("/api/password-reset/verify", json={"email": email, "code": code}).get_json()
        assert verified["verified"] is True and verified["code"] is None
        assert client.post("/api/password-reset/finish", json={
            "new_password": "a-new-password-1", "new_password_again": "different-1"}).status_code == 400
        done = client.post("/api/password-reset/finish", json=new)
        assert done.status_code == 200 and done.get_json() == {"email": email}
        assert client.get("/api/password-reset").get_json() == {"active": False}
        assert client.post("/api/signin", json={"email": email, "password": "long-enough-1"}).status_code == 400
        sign_in(client, email, "a-new-password-1")


def test_five_wrong_codes_cancel_the_reset(client):
    with new_account(client):
        email = _email_then_sign_out(client)
        code = client.post("/api/password-reset", json={"email": email}).get_json()["code"]
        wrong = "000000" if code != "000000" else "111111"
        for left in (4, 3, 2, 1):
            answer = client.post("/api/password-reset/verify", json={"email": email, "code": wrong}).get_json()
            assert f"{left} tr" in answer["error"]
        assert "cancelled" in client.post("/api/password-reset/verify", json={"email": email, "code": wrong}).get_json()["error"]
        assert client.get("/api/password-reset").get_json() == {"active": False}
        assert client.post("/api/password-reset/verify", json={"email": email, "code": code}).status_code == 400


def test_a_new_code_waits_a_moment_and_signing_in_ends_the_reset(client):
    with new_account(client):
        email = _email_then_sign_out(client)
        assert client.post("/api/password-reset", json={"email": email}).status_code == 200
        assert client.post("/api/password-reset", json={"email": email}).status_code == 400  # 30 seconds apart
        sign_in(client, email, "long-enough-1")
        assert client.get("/api/password-reset").get_json() == {"active": False}


def test_practice_accounts_can_reset_and_the_card_shows_the_new_password(client):
    email, old = practice("bob")
    sign_in(client, email, old)  # this test client is now a computer that has signed in to Bob
    client.post("/api/signout")
    try:
        started = client.post("/api/password-reset", json={"email": email}).get_json()
        assert started["practice"] is True
        assert client.post("/api/password-reset/verify", json={"email": email, "code": started["code"]}).status_code == 200
        unfit = {"new_password": "see https://scam.example", "new_password_again": "see https://scam.example"}
        assert client.post("/api/password-reset/finish", json=unfit).status_code == 400  # it would be shown to everyone
        new = {"new_password": "bob-forgot-1", "new_password_again": "bob-forgot-1"}
        assert client.post("/api/password-reset/finish", json=new).status_code == 200
        assert _hint_for(client, email) == "bob-forgot-1"  # nobody else is locked out
        sign_in(client, email, "bob-forgot-1")
    finally:
        _reset_outside_the_website(email, old)
        sign_in(client, email, old)
    assert _hint_for(client, email) == old
