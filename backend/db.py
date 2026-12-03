# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""The data layer: the only file that opens database connections.

Two ways in:

* as_owner()       - connects as the database user in DATABASE_URL (the owner). Row Level Security does
                     NOT apply. Used only for signing up and signing in, which must read auth.users.
* as_role(role, user_id)
                   - the same connection, but inside one transaction it switches to the role "anon" or
                     "authenticated" and says who the user is. Row Level Security DOES apply, so the
                     database itself decides which rows the user may see or change.

as_role() does exactly what Supabase does: SET LOCAL ROLE plus request.jwt.claims. So whatever a SQL session sees
after those two statements, as "authenticated" with Alice's id, is exactly what the website shows Alice.

A new connection per request keeps this simple to read. A real site would use a connection pool
(psycopg_pool) so it doesn't pay for a new connection every time.
"""
import json
from contextlib import contextmanager

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

APP_NAME = "taskboard-example"  # shows up as application_name in pg_stat_activity (the database's own list of connections)
ROLES = ("anon", "authenticated")

_database_url = ""


def init(database_url: str) -> None:
    global _database_url
    _database_url = database_url


def _connect() -> psycopg.Connection:
    # statement_timeout: no query from the website may run longer than 30 seconds. If a query waits on a lock
    # someone else is holding (for example an open transaction in a SQL tool), it gives up after 30 s instead of hanging.
    return psycopg.connect(_database_url, row_factory=dict_row, connect_timeout=5, application_name=APP_NAME,
                           options="-c statement_timeout=30s")


@contextmanager
def as_owner():
    """A connection as the owner. Leaving the with-block commits (or rolls back on an error) and closes it."""
    with _connect() as conn:
        yield conn


@contextmanager
def as_role(role: str, user_id: str | None = None):
    """A connection that runs as `role` ("anon" or "authenticated") for one transaction, with RLS on."""
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}")
    claims = {"role": role}
    if user_id:
        claims["sub"] = user_id  # auth.uid() in the policies reads this
    with _connect() as conn:
        with conn.transaction():
            # SET LOCAL lasts only until this transaction ends, so the role can never leak into a later query.
            conn.execute(sql.SQL("SET LOCAL ROLE {}").format(sql.Identifier(role)))
            conn.execute("SELECT set_config('request.jwt.claims', %s, true)", [json.dumps(claims)])
            yield conn


def slow_query(seconds: int) -> dict:
    """A testing aid: a query that just waits, so it can be seen (and cancelled) in pg_stat_activity."""
    with as_role("anon") as conn:
        conn.execute("SELECT pg_sleep(%s)", [seconds])
        return {"slept": seconds}


def ping() -> dict:
    """For the health check: which database, server version, and known hosting provider."""
    with as_owner() as conn:
        info = conn.execute(
            "SELECT current_database() AS database, current_setting('server_version') AS server_version"
        ).fetchone()
        host = conn.info.host.lower().rstrip(".")
        info["provider"] = "Neon" if host.endswith(".neon.tech") else None
        return info
