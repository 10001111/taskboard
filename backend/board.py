# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""The service layer: what the website can do with lists, tasks and announcements.

Notice what is NOT here: no "WHERE user_id = ..." anywhere. Every query runs through db.as_role(), so
Row Level Security in the database (database/01_schema.sql) keeps each user to their own rows. If a user
asks for a task that isn't theirs, the database simply finds no row, and the API answers 404.
"""
import json
import re
from datetime import datetime

import cache
import db
import migrations


class NotFound(Exception):
    pass


_PRACTICE_ANNOUNCEMENTS = {
    ("Welcome to Taskboard", "A simple board for your tasks. Look around as {{practice_alice}} or {{practice_bob}} "
     "(the sign-in card shows their passwords), then make your own account."),
    ("Try Row Level Security", "Sign in as {{practice_alice}}, then as {{practice_bob}}: each sees only their own lists. "
     "The database enforces it, not the website."),
}


def announcements() -> list[dict]:
    migrations.ensure_announcement_schema()
    rows = cache.get_json("taskboard:announcements:v2")
    if rows is None:
        with db.as_role("anon") as conn:
            rows = conn.execute(
                "SELECT id, title, body, published_at::text FROM public.announcements "
                "ORDER BY published_at DESC LIMIT 20"
            ).fetchall()
        cache.set_json("taskboard:announcements:v2", rows, seconds=60)
    if not any((row["title"], row["body"]) in _PRACTICE_ANNOUNCEMENTS for row in rows):
        return rows
    with db.as_owner() as conn:
        practice = conn.execute(
            "SELECT u.raw_user_meta_data->>'practice' AS practice, u.email, p.display_name "
            "FROM auth.users u LEFT JOIN public.profiles p ON p.user_id = u.id "
            "WHERE u.raw_user_meta_data->>'practice' IN ('alice', 'bob')"
        ).fetchall()
    names = {"alice": "Practice user", "bob": "Practice user"}
    for user in practice:
        names[user["practice"]] = (user["display_name"] or "").strip() or user["email"].split("@", 1)[0]
    return [
        {**row, "body": re.sub(r"\{\{practice_(alice|bob)\}\}", lambda match: names[match.group(1)], row["body"])}
        if (row["title"], row["body"]) in _PRACTICE_ANNOUNCEMENTS else row
        for row in rows
    ]


STATUSES = ("todo", "doing", "done")
PRIORITIES = ("high", "normal", "low")
MAX_DESCRIPTION = 2000

# Every task the API returns has these columns. status, position, description and due_at come from
# database/04_kanban_upgrade.sql; "done" is kept in step with status by that file's trigger.
TASK_COLUMNS = "id, list_id, title, done, status, position, description, due_at, details"


def _task(row: dict) -> dict:
    """A task row as JSON-friendly values: the due date as ISO 8601 text with its time zone, or None."""
    if row.get("due_at") is not None:
        row["due_at"] = row["due_at"].isoformat()
    return row


def _title(title) -> str:
    title = (title or "").strip() if isinstance(title, str) else ""
    if not 1 <= len(title) <= 200:
        raise ValueError("A task has 1 to 200 characters.")
    return title


def _status(status) -> str:
    if status not in STATUSES:
        raise ValueError("status must be todo, doing or done.")
    return status


def _description(text) -> str:
    if text is None:
        return ""
    if not isinstance(text, str):
        raise ValueError("description must be text.")
    text = text.strip()
    if len(text) > MAX_DESCRIPTION:
        raise ValueError(f"A description has at most {MAX_DESCRIPTION} characters.")
    return text


def _due(value) -> datetime | None:
    """None clears the due date. Otherwise ISO 8601 with a time zone, such as 2026-12-04T17:00:00Z."""
    if value in (None, ""):
        return None
    if not isinstance(value, str):
        raise ValueError("due_at must be a date and time, such as 2026-12-04T17:00:00Z.")
    try:
        when = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError("due_at must be a date and time, such as 2026-12-04T17:00:00Z.") from None
    if when.tzinfo is None:
        raise ValueError("due_at needs a time zone, such as Z or +01:00.")
    return when


def get_board(user_id: str) -> list[dict]:
    """The user's lists, each with its tasks in board order: column by column, top to bottom."""
    with db.as_role("authenticated", user_id) as conn:
        lists = conn.execute("SELECT id, name FROM public.lists ORDER BY created_at, id").fetchall()
        tasks = conn.execute(
            f"SELECT {TASK_COLUMNS} FROM public.tasks ORDER BY position, created_at, id"
        ).fetchall()
    for one in lists:
        one["tasks"] = [_task(t) for t in tasks if t["list_id"] == one["id"]]
    return lists


def create_list(user_id: str, name: str) -> dict:
    name = (name or "").strip()
    if not 1 <= len(name) <= 80:
        raise ValueError("A list name has 1 to 80 characters.")
    with db.as_role("authenticated", user_id) as conn:
        # user_id isn't sent: the column's DEFAULT auth.uid() fills it in, and the policy checks it.
        return conn.execute(
            "INSERT INTO public.lists (name) VALUES (%s) RETURNING id, name", [name]
        ).fetchone() | {"tasks": []}


def delete_list(user_id: str, list_id: int) -> None:
    with db.as_role("authenticated", user_id) as conn:
        if conn.execute("DELETE FROM public.lists WHERE id = %s", [list_id]).rowcount == 0:
            raise NotFound()


# The next free place at the bottom of a column. RLS limits the sub-select to this user's rows.
_BOTTOM_OF_COLUMN = "(SELECT coalesce(max(position), 0) + 1 FROM public.tasks WHERE list_id = %s AND status = %s)"


def create_task(user_id: str, list_id: int, title: str, priority: str | None = None, *,
                description: str | None = None, due_at: str | None = None, status: str = "todo") -> dict:
    title = _title(title)
    status = _status(status or "todo")
    description = _description(description)
    due = _due(due_at)
    details = {"priority": priority} if priority in PRIORITIES else {}
    with db.as_role("authenticated", user_id) as conn:
        # Only lists this user can see count, so a list_id that belongs to someone else is "not found".
        if conn.execute("SELECT 1 FROM public.lists WHERE id = %s", [list_id]).fetchone() is None:
            raise NotFound()
        return _task(conn.execute(
            "INSERT INTO public.tasks (list_id, title, status, description, due_at, details, position) "
            f"VALUES (%s, %s, %s, %s, %s, %s::jsonb, {_BOTTOM_OF_COLUMN}) RETURNING {TASK_COLUMNS}",
            [list_id, title, status, description, due, json.dumps(details), list_id, status],
        ).fetchone())


def update_task(user_id: str, task_id: int, changes: dict) -> dict:
    """Change any of: title, status, done, priority (None removes it), description, due_at (None clears it).

    Moving a card to another column (a new status, or ticking done) puts it at the bottom of that column.
    """
    sets, params = [], []
    new_status = None
    if "title" in changes:
        sets.append("title = %s")
        params.append(_title(changes["title"]))
    if "status" in changes:
        new_status = _status(changes["status"])
    elif "done" in changes:
        new_status = "done" if bool(changes["done"]) else "todo"
    if new_status is not None:
        # Setting status is enough: the trigger from 04_kanban_upgrade.sql sets done to match.
        sets.append("status = %s")
        params.append(new_status)
    if "description" in changes:
        sets.append("description = %s")
        params.append(_description(changes["description"]))
    if "due_at" in changes:
        sets.append("due_at = %s")
        params.append(_due(changes["due_at"]))
    if "priority" in changes:
        priority = changes["priority"]
        if priority is None or priority == "":
            sets.append("details = details - 'priority'")
        elif priority in PRIORITIES:
            sets.append("details = details || jsonb_build_object('priority', %s::text)")
            params.append(priority)
        else:
            raise ValueError("priority must be high, normal, low or empty.")
    if not sets:
        raise ValueError("Nothing to change.")

    with db.as_role("authenticated", user_id) as conn:
        current = conn.execute("SELECT list_id, status FROM public.tasks WHERE id = %s", [task_id]).fetchone()
        if current is None:
            raise NotFound()
        if new_status is not None and new_status != current["status"]:
            sets.append(f"position = {_BOTTOM_OF_COLUMN}")
            params += [current["list_id"], new_status]
        row = conn.execute(
            f"UPDATE public.tasks SET {', '.join(sets)} WHERE id = %s RETURNING {TASK_COLUMNS}",
            [*params, task_id],
        ).fetchone()
    if row is None:
        raise NotFound()
    return _task(row)


def set_done(user_id: str, task_id: int, done: bool) -> dict:
    """Tick or untick a task: the same as moving it to Done, or back to To do."""
    return update_task(user_id, task_id, {"done": bool(done)})


def delete_task(user_id: str, task_id: int) -> None:
    with db.as_role("authenticated", user_id) as conn:
        if conn.execute("DELETE FROM public.tasks WHERE id = %s", [task_id]).rowcount == 0:
            raise NotFound()
