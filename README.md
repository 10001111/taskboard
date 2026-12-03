# Example website: Taskboard

A small, beginner-friendly website with a **frontend**, a **backend** and a **PostgreSQL database**, made to be
used **alongside PgVault**. You create its database with PgVault, run the website, and then watch and change the
website's data from every PgVault page, from the Table Editor to API Keys.

It has three goals:

1. **Learn the architecture.** You see how a frontend, a backend and a database fit together
   ([docs/architecture.md](docs/architecture.md)), and then the same ideas applied to PgVault itself
   (`docs/pgvault-architecture-map.md`, kept on the owner's computer only, because PgVault's code is private).
2. **Test PgVault by hand.** A step-by-step test specification walks through every PgVault feature, with what to do
   in the website and what you should see ([docs/manual-test-spec.md](docs/manual-test-spec.md)).
3. **Build confidence.** You get to know where everything is in PgVault and move around it quickly.

## What the website does

Taskboard is a to-do list with accounts:

- Anyone can read the **announcements**.
- You can **sign up** or **sign in** (two practice users come with the sample data).
- Signed in, you have your own **lists**, each shown as a **Kanban board** with three columns: To do, In progress
  and Done. Drag a card to another column, or switch to the **List** view and tick it off.
- Open a card to see its **description**, **priority** and **due date**. A countdown shows the time left, and turns
  amber under a day and red when overdue. Moving the card to Done stops it.
- A **dark mode** button, a progress bar for each list, and a two-click **Delete** so nothing goes by accident.
- A **profile** for every account: click your name in the top bar to change your **picture**, your **name**, your
  sign-in **email** and your **password** (the email and the password need your current password). The sign-in
  page's practice-user hint always shows Alice's and Bob's current email and password, even after someone changes
  them. (The database keeps only a scrambled hash, so for these two practice accounts the website saves a readable
  copy whenever someone changes the password or signs in. Never give them a real password.)
- **Drawn pictures:** eight drawings anyone can pick as their picture. Alice and Bob are shared practice accounts,
  so their picture can only be a drawing: nobody can give them an offensive photo or a real person's face. A photo
  you upload to your own account is seen only by you.
- A **Testing tools** card holds a database query open for 20 seconds, so PgVault's Server, Logs and Locks views
  have something of the website's to show (and cancel).
- Each user sees **only their own** lists. The database enforces this with Row Level Security (RLS), the same
  mechanism PgVault's Database, SQL Editor (Run as), Access and Advisors pages work with.

## Folder map

```
example-website/
├── README.md                 ← you are here
├── requirements.txt          ← the Python packages the backend needs
├── vercel.json · api/index.py ← how Vercel runs the same backend online (see "Online" below)
├── .python-version           ← the Python version Vercel uses (3.12)
├── .env.example              ← copy to .env and fill in (the database address, a secret key)
├── frontend/                 ← what runs in your browser: HTML, CSS, JavaScript
│   ├── index.html            ← the page
│   ├── styles.css            ← how it looks
│   ├── app.js                ← what it does: calls the backend's /api/... with fetch()
│   └── avatars/              ← the eight drawn pictures (SVG)
├── backend/                  ← what runs on your computer: Python + Flask
│   ├── app.py                ← web layer: routes (URLs) → JSON answers; serves the frontend
│   ├── auth.py               ← sign up / sign in against auth.users (the table PgVault's Authentication page shows)
│   ├── board.py              ← service layer: lists, tasks, announcements
│   ├── profiles.py           ← service layer: your picture, name, email and password; the practice-user hint
│   ├── db.py                 ← data layer: the only file that connects to PostgreSQL
│   ├── cache.py              ← optional Redis (a visit counter and a 60-second cache)
│   └── config.py             ← reads .env
├── database/                 ← SQL you run in PgVault's SQL Editor
│   ├── 00_online_setup.sql   ← ONLINE databases only: what PgVault's Setup does, for hosts with no superuser
│   ├── 01_schema.sql         ← tables, grants and RLS policies
│   ├── 02_seed.sql           ← sample data: Alice, Bob, their lists and tasks
│   ├── 03_practice_queries.sql ← queries to try with "Run as"
│   ├── 04_kanban_upgrade.sql ← the board's columns (status, position, description, due_at) and a trigger
│   ├── 05_profiles.sql       ← public.profiles (name, picture) with RLS; marks the practice accounts
│   ├── 06_avatar_presets.sql ← the drawn pictures (profiles.avatar_preset)
│   └── move_to_online.ps1    ← copies this computer's data to an empty online database
├── tests/test_api.py         ← automatic checks of the API and of RLS
└── docs/
    ├── architecture.md           ← frontend, backend, database, explained for beginners
    ├── pgvault-architecture-map.md ← PgVault's own architecture in the same terms (local only, git-ignored)
    ├── prompt-log.md             ← the owner's prompts for this site, word for word (local only, git-ignored)
    └── manual-test-spec.md       ← the hands-on test of every PgVault feature
```

## Before you start

- **PgVault 1.4.0 or later.** Older copies (such as 1.1.0) have no Redis pages, no Redis advisors and no MCP Redis
  tools. Install the latest setup first: it upgrades in place and keeps your settings. The test specification is
  written for 1.4.0.
- **PostgreSQL 16 or later** on this computer (you have PostgreSQL 18 on port 5432), and the password of a
  **superuser** (normally `postgres`). PgVault asks for it once for **Setup**, and doesn't save it.
- **Python 3.12 or later** (you have 3.13 at `C:\Python313\python.exe`).

## Quick start (about 15 minutes)

The full version, with what you should see at each step, is part 1 of
[docs/manual-test-spec.md](docs/manual-test-spec.md).

1. **Make the database in PgVault.** Projects → **Add project**: Name `taskboard`, Main database: type
   `taskboard` (a new name, so PgVault creates it), Folder: this `example-website` folder. Then **Open project**.
2. **Run Setup.** On the Database page (or Authentication, or Storage) a banner offers **Set up…** (set up auth and
   storage). Enter the superuser password. This creates `auth.users`, `auth.uid()` and the roles `anon`,
   `authenticated`, `service_role`.
3. **Create the tables.** SQL Editor → open `database/01_schema.sql`, paste it, **Run**. Then the same for
   `database/02_seed.sql`, then `database/04_kanban_upgrade.sql`, `database/05_profiles.sql` and
   `database/06_avatar_presets.sql`. (Set up before these existed? Run only the ones you haven't, then restart the website. Each is safe to run twice.)
4. **Connect the website.** Project Overview → **Copy .env line**. In this folder, copy `.env.example` to `.env`,
   paste the line over the `DATABASE_URL=` line, and replace `YOUR_PASSWORD` with your database user's password.
   Make a `SECRET_KEY`:

   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

5. **Install and start the website** (in PowerShell, in this folder):

   ```powershell
   cd path\to\example-website
   python -m venv .venv                                       # once
   .\.venv\Scripts\python -m pip install -r requirements.txt   # once
   .\.venv\Scripts\python backend\app.py
   ```

   If `.venv` is missing, make it first with `C:\Python313\python -m venv .venv`.

6. **Open it:** <http://127.0.0.1:5000/>. Sign in as `alice@example.com` / `alice-practice`.

7. **Optional: run the automatic checks** (with `.env` filled in):

   ```powershell
   .\.venv\Scripts\python -m pytest tests -v
   ```

## Online (Vercel)

The same code runs as a public website on Vercel, against a PostgreSQL database on the internet (Neon). Vercel
calls `api/index.py`, which loads the same Flask app, on Python 3.12 (`.python-version`). Online mode is switched
on with `TASKBOARD_ONLINE=1`:

| On your computer | Online (`TASKBOARD_ONLINE=1`) |
|---|---|
| Everything on the profile card can change | Alice's and Bob's name, email and password are locked (anyone can use those accounts) |
| Testing tools card (the 20-second slow query) | Hidden, and `/api/slow` refuses: anyone could tie up the database with it |
| Session cookie over plain HTTP | Session cookie over HTTPS only (`Secure`) |
| Any number of accounts | At most 500 (`MAX_ACCOUNTS`), so the free database can't be filled up |

Everywhere: Alice and Bob may only use drawn pictures, and every page is sent with headers that stop other sites
from showing it in a frame (a look-alike can't wrap the real site) and only let this site's own scripts run.

Setting it up, once:

1. **The database.** In Vercel, open the project → **Storage** → **Create Database** → **Neon** (free). Vercel adds
   `DATABASE_URL` and `DATABASE_URL_UNPOOLED` to the project by itself; the website uses the unpooled one.
2. **The tables.** PgVault's Setup needs a superuser, which Neon doesn't give, so run
   `database/00_online_setup.sql` first instead, as the owner (`neondb_owner`), then 01, 02, 04, 05 and 06.
   You can do this from PgVault: add the Neon server (its host, `neondb_owner` and password from Neon's
   **Connect** box), open the database, and use the SQL Editor as on your computer.
   **Or move your computer's data there instead**: `.\database\move_to_online.ps1 -Target
   "postgresql://neondb_owner@<host>/neondb"` builds the same tables (00, 01, 04, 05, 06) in an empty online
   database and copies every account, list, task and profile. It asks for the online password itself, never saves
   it, and only reads your computer's database.
3. **The secret key.** Project → **Settings** → **Environment Variables**: `SECRET_KEY` = a long random value
   (`python -c "import secrets; print(secrets.token_hex(32))"`), and `TASKBOARD_ONLINE` = `1`. Then **Redeploy**.

## Safety

- On your computer, the website listens on `127.0.0.1` only. The online copy is a separate website with its own
  database: nothing on your computer is reachable from the internet.
- `.env` holds your database password, and `.gitignore` keeps it out of git. Never paste it into chat, issues or
  screenshots.
- The practice passwords in `02_seed.sql` are for throw-away practice data only.
- The backend connects as the database owner and switches to `anon`/`authenticated` for every website query. A
  real production site would use a separate login role with fewer rights; [docs/architecture.md](docs/architecture.md)
  explains why and how.

## Verified

Checked on 2026-12-02 against a throw-away PostgreSQL 18 server prepared exactly as PgVault's Setup does
(`0001_supabase_core.sql`): the schema and seed load cleanly, the 9 API tests pass, the practice queries behave as
their comments say, cancelling the slow query from another session and holding a row lock both behave as the
test specification describes, and PgVault's own advisor checks report just the intended lesson (*Foreign key without an
index* on `public.tasks`), plus the two Storage notes that Setup always produces.

## Copyright and license

Copyright (c) 2026 10001111. **All rights reserved.** This is not open-source software, and its repository is
private. Being able to see the code gives no right to copy, change, republish or run it as a public website, or to
pass it off as someone else's. See [LICENSE](LICENSE).

**Official source:** https://github.com/10001111. Every file carries the copyright line, and the website's footer
shows it. A copy elsewhere, or a look-alike website, is not from the author: please report it by opening an issue.
