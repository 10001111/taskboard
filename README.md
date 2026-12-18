# Taskboard

A simple to-do website: your tasks on a board, private to you. It is small on purpose: a **frontend**, a **backend**
and a **PostgreSQL database**, written so that a beginner can read every file and see how a real website fits
together.

**Try it online:** https://taskboard-six-iota.vercel.app

## Why it exists

A task written down is a task your mind can let go of. Taskboard gives your tasks one place to live, shows at a
glance what is waiting, what is moving and what is done, and keeps your own lists private. The shared practice
accounts let you explore the website; do not put sensitive personal information in them.

## How to use it

1. **Sign in.** Two practice accounts come with the website, Alice and Bob; the sign-in card shows their current
   email and password. Or press **Create account** and make your own in a few seconds. Trying is the fastest way
   to understand.
2. **Make a list.** Press **+ New list** and name it, for example Homework or Groceries. One list for each part of
   your life keeps each one small enough to finish.
3. **Add tasks.** Each task is a card in the **To do** column. Open a card to add a **description**, a
   **priority** and a **due date**.
4. **Move cards along.** Drag a card to **In progress** when you start and to **Done** when you finish. Or switch to
   the **List** view and tick tasks off. Seeing progress is what keeps people going, so each list has a progress
   bar.
5. **Watch the countdown.** A card with a due date counts down: amber when less than a day is left, red when it's
   overdue. Moving the card to Done stops the clock.
6. **Make it yours.** Click your name in the top bar to change your **picture**, your **name**, your sign-in
   **email** or your **password**. Changing the email or the password asks for your current password first, so
   nobody who finds your device unlocked can lock you out. The practice accounts are shared: their email and password
   appear on the sign-in card, and anyone using them can change their details. Their names and passwords must not
   contain links, email addresses or blocked words. Never use a personal email or password.
7. **Chat with the others.** The **Chat** sidebar opens for every signed-in account. People using Alice or Bob
   share that practice account's room; signed-up accounts share a separate members' room. Make up a nickname
   in the field at the top, then type in the prompt bar at the bottom: Enter sends, Shift+Enter starts a new line.
   The site adds a suffix to your chosen name that is unique across all rooms: four characters, expanding to six
   when at least 50 visitors are connected to your room. Use the emoji picker in the prompt bar. In the members' room, **Reset chat room** deletes
   every message for everyone, after you confirm; it can't be undone. Alice's and Bob's rooms can't be reset;
   instead a countdown shows when their conversation reloads each Monday at 00:00 UTC (the refresh deletes nothing).
   The **Rules & info** tab explains who is in the room, the roles (everyone is equal; the filter is the referee)
   and each rule with its reason. The sidebar counts connected browser sessions (including AFK), not necessarily
   different people; open the count in Chat to see visitors' Online, AFK and Offline statuses. AFK means five
   minutes without activity. A visitor becomes Offline after 90 seconds without a heartbeat and remains listed for
   15 minutes; sleeping or disconnected browsers may therefore appear offline. Fold the sidebar away with the arrow on its left edge when you want the whole
   screen for your board; a badge counts what you missed. Chat is shared, but your lists and profile stay private,
   except that the shared practice accounts' names appear in public announcements.
8. **Forgot your password?** Press the link under **Sign in** and type your email. A real website would email you a
   code; this one prints a 6-digit code in your browser's **console** (press F12 and open the Console tab), and a
   small notice under the top bar says so. The code only appears in a browser where you have signed in to that
   account before, never on anyone else's computer, because a reset anyone could ask for would let anyone in. Press
   **Enter your code** in the notice, type your email and the code, then choose a new password. The code lasts 10
   minutes and allows 5 wrong tries. Alice and Bob can try it too, once you've signed in to them in this browser:
   their new password then shows on the sign-in card for everyone, so nobody is locked out (which is also why it
   can't contain links or rude words).
9. **Dark mode** is one click away in the top bar. **Delete** always takes two clicks, so nothing goes by accident.

The **Announcements** card is news for everyone, signed in or not. The sample announcements use the current
practice-account profile names; open pages refresh them every 30 seconds and when returning to the tab. Custom
announcements are left as written. Public things stay public; your lists never are.

## How it keeps your lists private

Each user sees **only their own** lists. This isn't a promise the website's code makes: the **database itself**
enforces it, with a feature called Row Level Security (RLS). Every time the website asks for tasks, the database
adds the rule "only this person's rows" by itself. A bug in the website can't show you someone else's list, because
the database never hands it over.

Passwords are never stored as you type them. The database keeps only a scrambled copy (a **bcrypt hash**) that can
check a password but can't be turned back into it. What isn't kept can't be stolen.

One exception, and it is deliberate: Alice and Bob are shared practice accounts. So that everyone can always use
them, the website keeps a readable copy of *their* passwords to show on the sign-in card. Never give either of them
a real password. For the same reason, their picture can only be one of the website's eight drawings: nobody can give
a shared account an offensive photo or a real person's face. A photo you upload to your own account is seen only by
you.

Chat is public to everyone in its room, so it protects itself: messages are short (300 characters), each visitor
may send one every 3 seconds, links and email addresses are refused (a public chat is where scams spread), common
swear words and slurs are refused, and only the latest 100 messages are kept. Alice's room, Bob's room and the
members' room are separate. Any registered account can reset the members' room; the practice rooms can't be reset. Never share passwords or personal details in chat.

## How it is built

```
Your browser  ──HTTP + JSON──▶  Backend (Python + Flask)  ──SQL──▶  PostgreSQL
 (frontend/)                     (backend/)                          (database/)
```

| Layer | What it does | What it never does |
|---|---|---|
| **Frontend** (`frontend/`) | Shows the board and reacts to clicks | Talks to the database, or holds secrets: anyone can read its code |
| **Backend** (`backend/`) | Checks who you are and what is allowed, then asks the database | Trusts what the browser sends without checking it |
| **Database** (`database/`) | Stores everything, and refuses rows you may not see | Hands out anyone's password |

Each layer protects you even if the one above it makes a mistake. [docs/architecture.md](docs/architecture.md)
explains every part for beginners, with diagrams.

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
├── backend/                  ← what runs on the server: Python + Flask
│   ├── app.py                ← web layer: routes (URLs) → JSON answers; serves the frontend
│   ├── auth.py               ← sign up / sign in against auth.users (the table of accounts)
│   ├── board.py              ← service layer: lists, tasks, announcements
│   ├── profiles.py           ← service layer: your picture, name, email and password; the practice-user hint
│   ├── db.py                 ← data layer: the only file that connects to PostgreSQL
│   ├── chat.py               ← service layer: chat rooms
│   ├── password_reset.py     ← forgot your password: a code only for a computer you've signed in on
│   ├── moderation.py         ← the chat's filter: no links, no swear words or slurs
│   ├── copies.py             ← records where copies of the website run
│   ├── cache.py              ← optional Redis (a visit counter and a 60-second cache)
│   └── config.py             ← reads .env
├── database/                 ← SQL you run once, in order, to build the database
│   ├── 00_setup.sql          ← the groundwork: roles, the accounts table, password hashing
│   ├── 01_schema.sql         ← tables, grants and the privacy rules (RLS policies)
│   ├── 02_seed.sql           ← sample data: Alice, Bob, their lists and tasks
│   ├── 03_practice_queries.sql ← see RLS at work for yourself
│   ├── 04_kanban_upgrade.sql ← the board's columns (status, position, description, due date) and a trigger
│   ├── 05_profiles.sql       ← account profiles
│   ├── 06_avatar_presets.sql ← the drawn pictures
│   ├── 07_chat.sql           ← a chat room for each practice account
│   ├── 08_chat_presence.sql  ← room-scoped visitor presence
│   ├── 10_chat_name_suffixes.sql ← unique chat name suffixes
│   ├── 11_member_chat.sql   ← shared members' room and room isolation
│   ├── 13_chat_reset.sql     ← registered accounts can empty the members' room
│   ├── 12_announcement_names.sql ← convert the original sample announcements to name templates
│   ├── 14_copy_sightings.sql ← where copies of the website run (only the owner can read it)
│   └── move_to_online.ps1    ← copies this computer's data to an empty online database
├── tests/test_api.py         ← automatic checks of the API and of the privacy rules
└── docs/
    ├── architecture.md       ← frontend, backend, database, explained for beginners
    ├── api-with-curl.md      ← talk to the API yourself with curl, and what HTTPS protects
    └── taskboard.postman_collection.json ← the same requests, to import into Postman
```

## Run it on your computer (about 15 minutes)

You need **PostgreSQL 16 or later** (with `psql`, which comes with it) and **Python 3.12 or later**.

1. **Make a database and its owner.** In `psql`, signed in as a superuser (normally `postgres`):

   ```sql
   CREATE ROLE taskboard_owner LOGIN CREATEROLE PASSWORD 'choose-a-password';
   CREATE DATABASE taskboard OWNER taskboard_owner;
   ```

   The website signs in as this owner, never as the superuser: give each program only the power it needs.
2. **Build the tables.** In this folder, run the SQL files in order, as the owner (it asks for the password):

   ```powershell
   foreach ($f in "00_setup", "01_schema", "02_seed", "04_kanban_upgrade", "05_profiles", "06_avatar_presets", "07_chat", "08_chat_presence", "10_chat_name_suffixes", "11_member_chat", "13_chat_reset", "14_copy_sightings") {
       psql "postgresql://taskboard_owner@localhost:5432/taskboard" -v ON_ERROR_STOP=1 -f "database\$f.sql"
   }
   ```

   Run `01` and `02` only once; the others are safe to run again. `03_practice_queries.sql` isn't part of the build: it is for you to
   explore with afterwards.
3. **Connect the website.** Copy `.env.example` to `.env`, put the owner's password in `DATABASE_URL`, and make a
   `SECRET_KEY`:

   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

4. **Install and start the website** (in PowerShell, in this folder):

   ```powershell
   python -m venv .venv                                       # once
   .\.venv\Scripts\python -m pip install -r requirements.txt   # once
   .\.venv\Scripts\python backend\app.py
   ```

5. **Open it:** <http://127.0.0.1:5000/>. Sign in as `alice@example.com` / `alice-practice`.

6. **Optional: run the automatic checks** (with `.env` filled in). They make and delete their own test accounts,
   so point them at a practice database, not the online one:

   ```powershell
   .\.venv\Scripts\python -m pytest tests -v
   ```

On your computer only, a **Testing tools** card keeps one database request busy for 20 seconds, so you can see the
page wait patiently and explain what happened if the request is stopped early.

## Online (Vercel)

The same code runs as a public website on Vercel, against a PostgreSQL database on the internet (Neon). Vercel
calls `api/index.py`, which loads the same Flask app, on Python 3.12 (`.python-version`). Online mode is switched
on with `TASKBOARD_ONLINE=1`, because a public website must assume some visitors mean harm:

| On your computer | Online (`TASKBOARD_ONLINE=1`) |
|---|---|
| Profile details can change | Profile details can change; practice-account sign-in details are public and shared |
| Testing tools card (the 20-second slow query) | Hidden, and `/api/slow` refuses: anyone could tie up the database with it |
| Session cookie over plain HTTP | Session cookie over HTTPS only (`Secure`) |
| Any number of accounts | At most 500 (`MAX_ACCOUNTS`), so the free database can't be filled up |

Everywhere: every page is sent with headers that stop other sites from showing it in a frame (a look-alike can't
wrap the real site), only let this site's own scripts run, and refuse the camera, microphone and location.

**HTTPS only.** Online, a plain `http://` address is sent to `https://` (`308`), and the browser is told to use
HTTPS alone for two years (`Strict-Transport-Security`), so passwords and lists always travel encrypted. Want to
see it, or call the API without the page? [docs/api-with-curl.md](docs/api-with-curl.md) walks through it with curl,
and [docs/taskboard.postman_collection.json](docs/taskboard.postman_collection.json) has the same requests for Postman.

Setting it up, once:

1. **The database.** In Vercel, open the project → **Storage** → **Create Database** → **Neon** (free). Vercel adds
   `DATABASE_URL` and `DATABASE_URL_UNPOOLED` to the project by itself; the website uses the unpooled one.
2. **The tables.** Run the same files as on your computer (`00`, `01`, `02`, `04`, `05`, `06`, `07`, `08`, `10`, `11`), as the owner
   (`neondb_owner`), with the address from Neon's **Connect** box. `00_setup.sql` needs no superuser, which is
   exactly what Neon doesn't give. **Or move your computer's data there instead**:
   `.\database\move_to_online.ps1 -Target "postgresql://neondb_owner@<host>/neondb"` builds the same tables in an
   empty online database and copies every account, list, task and profile. It asks for the online password itself,
   never saves it, and only reads your computer's database.
3. **The secret key.** Project → **Settings** → **Environment Variables**: `SECRET_KEY` = a long random value
   (`python -c "import secrets; print(secrets.token_hex(32))"`), and `TASKBOARD_ONLINE` = `1`. Then **Redeploy**.

Existing databases receive the chat updates automatically when a signed-in account first opens chat. The backend
applies the registered SQL files transactionally and records them in `public.taskboard_migrations`; the database
owner must have permission to change the chat tables. For a new database, still run the setup files above first.
New chat migrations must be added to `CHAT_MIGRATIONS` in `backend/migrations.py` and be safe to run on existing
data; never edit a migration that has already been published. The announcement template migration is applied
automatically when announcements are first requested and only changes the original, unedited samples. The
copy-report table (`14_copy_sightings.sql`) is applied when the first report arrives.

## Safety

- On your computer, the website listens on `127.0.0.1` only. The online copy is a separate website with its own
  database: nothing on your computer is reachable from the internet.
- `.env` holds your database password, and `.gitignore` keeps it out of git. Never paste it into chat, issues or
  screenshots.
- The practice passwords in `02_seed.sql` are for throw-away practice data only.
- The backend connects as the database owner and switches to `anon` (visitors) or `authenticated` (signed-in
  users) for every website query, so the privacy rules always apply. A real production site would use a separate
  login role with fewer rights; [docs/architecture.md](docs/architecture.md) explains why and how.

## Copyright and license

Copyright (c) 2026 10001111. **All rights reserved.** This is not open-source software, even though its repository
is public. Being able to see the code gives no right to copy, change, republish or run it as a public website, or to
pass it off as someone else's. GitHub's terms let anyone view the repository and fork it on GitHub, and nothing
more: a fork stays under the same terms. See [LICENSE](LICENSE).

**Official source:** https://github.com/10001111. Every file carries the copyright line, and the website's footer
shows it. A copy elsewhere, or a look-alike website, is not from the author: please report it by opening an issue.

A copy of the page running at another address reports that address to the official website, at most once a day
per browser (`backend/copies.py`). Nothing about its visitors is sent. The owner sees the reports with
`SELECT * FROM public.copy_sightings ORDER BY last_seen DESC;`.
