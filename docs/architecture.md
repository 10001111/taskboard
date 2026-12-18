# How Taskboard is built: frontend, backend and database

This page explains the website's architecture for someone new to it. Read it with the code open: every idea points
at a file, because an idea you can find in the code is an idea you can trust.

## The big picture: three layers

```mermaid
flowchart LR
    subgraph Browser["Your browser"]
        FE["Frontend<br/>frontend/index.html · styles.css · app.js"]
    end
    subgraph Computer["Your computer"]
        BE["Backend (Python + Flask)<br/>backend/app.py → auth.py / board.py → db.py"]
        PG[("PostgreSQL<br/>database: taskboard")]
        RD[("Redis (optional)")]
    end
    FE -- "HTTP + JSON<br/>fetch('/api/board')" --> BE
    BE -- "SQL over a<br/>PostgreSQL connection" --> PG
    BE -. "cache, counter" .-> RD
```

| Layer | Where it runs | What it is responsible for | What it must never do |
|---|---|---|---|
| **Frontend** | In the browser | Showing things and reacting to clicks | Talk to the database directly, or hold secrets. Anyone can read its code (press F12) |
| **Backend** | On a computer you control | Checking who you are, deciding what is allowed, talking to the database | Trust what the browser sends without checking it |
| **Database** | PostgreSQL | Storing data safely, and (with RLS) refusing rows a user may not see | Hand out the owner's password |

Each layer trusts the one below it a little less than it trusts itself: the frontend can be changed by anyone, so
the backend checks everything it sends, and the backend can have bugs, so the database refuses rows a user may not
see. Safety comes from layers that don't depend on each other being perfect.

## The frontend (`frontend/`)

- `index.html` is the structure: the announcements card, the sign-in form, the board, and a `<template>` for one list.
- `styles.css` is the look. Plain CSS, no framework.
- `app.js` is the behaviour. Its one important helper is `api(method, path, data)`: every button ends up calling it,
  and it calls the backend with `fetch()` and reads the JSON answer.

Two habits are worth copying:

1. **Text goes on the page with `textContent`, never `innerHTML`.** A task called `<script>…</script>` is shown as
   text instead of running. This prevents cross-site scripting (XSS).
2. **After every change, reload from the server** (`act()` then `loadBoard()`). The page then always shows what the
   database really holds, even when something changed it from another tab or device.

## The backend (`backend/`): three small layers of its own

```mermaid
flowchart TB
    R["app.py: web layer<br/>URLs, JSON in and out, the sign-in cookie"] --> S1["auth.py<br/>sign up / sign in"]
    R --> S2["board.py: service layer<br/>lists, tasks, announcements"]
    R --> S3["profiles.py: service layer<br/>picture, name, email, password"]
    S1 --> D["db.py: data layer<br/>as_owner() · as_role()"]
    S2 --> D
    S3 --> D
    S2 --> C["cache.py (optional Redis)"]
    D --> PG[("PostgreSQL")]
```

| File | Layer | Job |
|---|---|---|
| `app.py` | Web | Maps URLs such as `GET /api/board` to functions, turns errors into JSON with the right status code (400, 401, 404, 500), and keeps the signed-in user's id in a signed cookie |
| `auth.py` | Service | Sign up and sign in against `auth.users`, with bcrypt hashing done inside PostgreSQL |
| `board.py` | Service | What the website can do: read announcements, list a user's lists and tasks, add, move between columns, edit and delete them |
| `profiles.py` | Service | Your picture and name (`public.profiles`, as `authenticated`, so RLS applies) and your email and password (`auth.users`, as the owner, only after checking your current password); the practice accounts' current emails for the sign-in page, and whether their practice passwords still work |
| `db.py` | Data | The only place that opens a database connection |
| `chat.py` | Service | Chat: separate practice rooms and one shared members' room (`public.chat_messages`, as `authenticated`, with RLS separating rooms), the limits, trimming to the latest 100, and the members' room reset |
| `moderation.py` | Service | The chat's filter: refuses links and email addresses, and common swear words and slurs (also as `sh1t` or `f u c k`), whole words only |
| `copies.py` | Service | Records where copies of the website run: a copy's page reports its address to `/api/ping`, which saves it in `public.copy_sightings` (as `anon`, through a function; only the owner can read the table) |
| `cache.py` | Optional | Redis: a visit counter and a 60-second cache of the announcements |
| `config.py` | Settings | Reads `.env`, and refuses to start with a missing or placeholder value |

Why split it like this? Each file has one reason to change. When a page looks wrong, look in the frontend. When an
answer is wrong, look in `board.py`. When the database refuses something, look at `01_schema.sql` and `db.py`.

### The API

| Method and path | Who | What it does |
|---|---|---|
| `GET /api/health` | anyone | Is the database reachable? Which database, PostgreSQL version and known provider? |
| `GET /api/announcements` | anyone | The announcements, read as the role `anon` |
| `POST /api/signup` · `POST /api/signin` · `POST /api/signout` | anyone | Accounts |
| `GET /api/me` | anyone | Who is signed in (or nobody) |
| `GET /api/board` | signed in | Your lists, each with its tasks |
| `POST /api/lists` · `DELETE /api/lists/<id>` | signed in | Add or delete a list |
| `POST /api/tasks` · `PATCH /api/tasks/<id>` · `DELETE /api/tasks/<id>` | signed in | Add a task; change it (send only what changes: `status`, `done`, `title`, `priority`, `description`, `due_at`); delete it |
| `GET /api/practice-users` | anyone | The practice accounts' current emails and passwords, for the sign-in page's hint. A password is `null` when the website doesn't know a working one (after an administrator resets it, until someone signs in with the new one) |
| `GET /api/profile` · `PATCH /api/profile` | signed in | Your profile; change your name (`display_name`) |
| `POST /api/profile/email` | signed in | Change your sign-in email: `{"email", "password"}` (your current password) |
| `GET /api/password-reset` | anyone | Is a forgotten-password reset waiting in THIS browser: `{"active", "email", "verified", "code", "expires_at"}`. The code is only ever sent to the browser that asked, and the page prints it in that browser's console |
| `POST /api/password-reset` | anyone | Ask for a 6-digit code: `{"email"}`. Only works in a browser where that account has signed in before (a signed, HttpOnly `taskboard_device` cookie remembers it); everywhere else the answer is the same "this browser hasn't signed in to an account with that email", so nobody can probe for accounts. One code every 30 seconds |
| `POST /api/password-reset/verify` | anyone | `{"email", "code"}`: both must match. 5 wrong tries cancel the code; it lasts 10 minutes |
| `POST /api/password-reset/finish` | anyone | After a verified code, in the same browser: `{"new_password", "new_password_again"}`. On Alice or Bob the new password goes onto the sign-in card for everyone (so it must pass the chat's word filter) |
| `DELETE /api/password-reset` | anyone | Cancel the reset waiting in this browser |
| `POST /api/profile/password` | signed in | Change your password: `{"current_password", "new_password", "new_password_again"}`. The new one must be 8 characters to 72 bytes and differ from the current one |
| `PUT /api/profile/avatar-preset` | signed in | Use one of the drawn pictures: `{"preset": "fox"}` (fox, owl, cat, whale, robot, cactus, planet, rocket). For Alice and Bob it's the only kind of picture; an upload answers 403 |
| `GET` · `PUT` · `DELETE /api/profile/avatar` | signed in | Your picture: get it, replace it (the body is the image, PNG, JPEG or WebP, at most 512 KB; its first bytes must match its type), remove it |
| `GET /api/chat` | signed in | The account's chat room (Alice's, Bob's or the members'): the latest messages, or with `?after=<id>` only newer ones (the page asks every 4 seconds). Each message says `mine: true/false`, never who sent it |
| `POST /api/chat` | Alice or Bob | Send a message: `{"nickname", "body"}`. Refused with 400 for links, blocked words, more than 300 characters, or sooner than 3 seconds after your last one |
| `DELETE /api/chat` | registered accounts | Reset the members' room: deletes every message in it, for everyone, and records when (`reset_at` in `GET /api/chat`, so open pages clear their lists). 403 for Alice and Bob |
| `GET /api/stats` | anyone | The visit count (only with Redis) |
| `POST /api/slow` | anyone | Testing aid: holds one query open for up to 25 seconds, to show how the page behaves when the database is slow (off on the public site) |

## The database (`database/`): where the real security lives

### Tables

```mermaid
erDiagram
    AUTH_USERS ||--o{ LISTS : owns
    AUTH_USERS ||--o{ TASKS : owns
    LISTS ||--o{ TASKS : contains
    AUTH_USERS ||--|| PROFILES : has
    AUTH_USERS ||--o{ CHAT_MESSAGES : "is the room of"
    AUTH_USERS {
        uuid id PK
        text email
        text encrypted_password "bcrypt hash, never the password itself"
        timestamptz banned_until
    }
    LISTS {
        bigint id PK
        uuid user_id FK "DEFAULT auth.uid()"
        text name
    }
    TASKS {
        bigint id PK
        bigint list_id FK "no index yet (see 01_schema.sql)"
        uuid user_id FK "DEFAULT auth.uid()"
        text title
        boolean done "kept in step with status by a trigger"
        text status "todo, doing or done: the board's column"
        integer position "place in its column"
        text description
        timestamptz due_at "the countdown counts to it"
        jsonb details "priority lives here"
    }
    PROFILES {
        uuid user_id PK "and FK; DEFAULT auth.uid()"
        text display_name
        bytea avatar "the picture, at most 512 KB"
        text avatar_type "image/png, image/jpeg or image/webp"
    }
    CHAT_MESSAGES {
        bigint id PK
        uuid user_id FK "the author account; DEFAULT auth.uid()"
        text room_key "alice, bob or members; derived from the account"
        text nickname "who wrote it, as they named themselves"
        text body "at most 300 characters"
        text sender "a random id per browser, never shown"
    }
    ANNOUNCEMENTS {
        bigint id PK
        text title
        text body
    }
```

The columns `status`, `position`, `description` and `due_at` come from `database/04_kanban_upgrade.sql`, a
**migration**: a change to a table that already holds data. The same file adds a **trigger**, a function the
database runs by itself before a task is saved: moving a card to Done sets `done = true`, and ticking `done`
(in the website's List view, or by hand in a SQL tool) moves the card to Done. The trigger runs as whoever
made the change, so Row Level Security still applies.

`auth.users`, the roles `anon` and `authenticated`, and the function `auth.uid()` come from
`database/00_setup.sql`, the first file you run. This is the same layout Supabase uses, so the ideas you learn here
carry over to Supabase projects unchanged.

### Grants and Row Level Security, in one sentence each

- **Grants** decide which **tables** a role may use: `anon` may read announcements; `authenticated` may read and
  change lists and tasks.
- **RLS policies** decide which **rows**: `authenticated` sees a list or task only where `user_id = auth.uid()`.

### How the backend becomes "Alice" in the database

This is the most important idea in the project. It lives in `db.py`, in `as_role()`:

```sql
BEGIN;
SET LOCAL ROLE authenticated;                                    -- act as the role the policies are written for
SELECT set_config('request.jwt.claims', '{"sub": "<Alice''s id>", "role": "authenticated"}', true);
SELECT id, name FROM public.lists;                               -- RLS: only Alice's lists come back
COMMIT;                                                          -- the role and the claims end here
```

`auth.uid()` reads `sub` from `request.jwt.claims`, so the policy `user_id = (select auth.uid())` keeps Alice to
her own rows. You can run the same statements yourself in any SQL tool (`database/03_practice_queries.sql` shows
how) and see exactly what the website will show Alice, before you click anything in it.

```mermaid
sequenceDiagram
    actor U as You (browser)
    participant F as app.js
    participant A as app.py
    participant B as board.py
    participant D as db.py
    participant P as PostgreSQL
    U->>F: drag "Milk" to Done
    F->>A: PATCH /api/tasks/3 {"status": "done"} (+ sign-in cookie)
    A->>A: cookie says user_id = Alice
    A->>B: update_task(Alice, 3, status=done)
    B->>D: as_role("authenticated", Alice)
    D->>P: SET LOCAL ROLE authenticated; set_config(claims)
    B->>P: UPDATE public.tasks SET status = 'done', position = … WHERE id = 3 RETURNING …
    P->>P: trigger tasks_sync_done sets done = true
    P-->>B: 1 row (it is Alice's) or 0 rows (it isn't: RLS hid it)
    B-->>A: the row, or NotFound
    A-->>F: 200 + JSON, or 404
    F->>A: GET /api/board (reload)
```

### Signing in

`auth.py` never sees a stored password. PostgreSQL compares the hash itself:

```sql
SELECT id FROM auth.users WHERE email = $1 AND encrypted_password = extensions.crypt($2, encrypted_password);
```

Changing a password works the same way: one `UPDATE auth.users SET encrypted_password = extensions.crypt($new,
extensions.gen_salt('bf')) ... WHERE id = $me AND encrypted_password = extensions.crypt($current, encrypted_password)`.
If the current password is wrong, no row matches and nothing changes. The website never logs a password.

One exception, for the practice hint only: on the two accounts marked `{"practice": ...}`, a successful sign-in or
password change also saves the password in plain text as `raw_user_meta_data.practice_password` (and removes it
again when the seed's password is back). The sign-in page shows that copy, but only after PostgreSQL confirms it
still matches the hash. Every other account's password exists only as the hash.

Any tool that hashes with the same `extensions.crypt(..., gen_salt('bf'))` can add users who sign in here, and
setting `banned_until` to a future time locks a user out of the website until then.

## Online: the same code on Vercel

`api/index.py` is the only extra file: Vercel runs it as a serverless function, it imports `backend/app.py`, and
`vercel.json` sends every address to it, so the pages and the `/api/...` routes come from the same Flask app as on
your computer. Each request may start a fresh copy of the function, which is why nothing lives in memory between
requests: who is signed in is in the signed cookie, everything else is in PostgreSQL.

The database is Neon. Neon gives no superuser, which is why `database/00_setup.sql` needs only the database owner
to make the roles, `auth.users`, `auth.uid()` and pgcrypto: the same file works on your computer and online. With `TASKBOARD_ONLINE=1`
the backend keeps the practice accounts shared and their sign-in details public, turns the slow query
off, sends the session cookie over HTTPS only and stops new accounts at `MAX_ACCOUNTS` (500). Every response,
online or not, carries `X-Frame-Options: DENY` and a Content-Security-Policy (`frame-ancestors 'none'`,
`script-src 'self'`), so no other site can wrap the real one in a frame and no injected script can run.

## What a production site would do differently

This example favours code you can read in one sitting. Before putting something like it on the internet:

| Here | In production |
|---|---|
| The backend logs in as the database **owner**, then switches role | A dedicated login role that may only `SET ROLE anon/authenticated` and run a sign-in function. The owner's password never leaves the admin's hands |
| A new connection per request, each with a 30-second `statement_timeout` | A connection pool (`psycopg_pool`) |
| Flask's development server on 127.0.0.1 | A production server (waitress, gunicorn) behind HTTPS |
| A signed cookie with the user id | The same, plus expiry, CSRF tokens and rate limits on sign-in |
| Hand-run SQL files | Migrations (Alembic, or numbered files a tool applies), and a backup before each one |

## Where to go next

- [../README.md](../README.md): how to use the website, and how to run it on your computer.
- `database/03_practice_queries.sql`: watch Row Level Security keep each person to their own rows.

---

Copyright (c) 2026 10001111. All rights reserved. See [LICENSE](../LICENSE).
