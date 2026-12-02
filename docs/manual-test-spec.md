# PgVault manual test specification, with the Taskboard website

**What this is:** a hands-on walk through every feature of PgVault 1.4.0, page by page, from Project Overview to
API Keys. Most tests make a change in one place (PgVault or the website) and check it in the other. When you finish,
you will have used every page and every main button at least once, on data you understand.

**Who it's for:** you, the owner, learning to move around PgVault confidently and checking that each feature works.

**How long:** about 4 to 5 hours in total. Do one part per sitting; each part stands on its own once part 1 is done.

## How to use this document

- Every test has an **ID** (for example `TE-03`), a **Do** (the steps), an **Expect** (what you should see) and,
  where it applies, a **Website** step (what to do or check in Taskboard).
- Tick the box when a test passes. When it doesn't, write the ID in the [test log](#appendix-a-test-log) with what
  you saw. A screenshot helps, as long as it shows no password.
- **Your findings feed the PgVault agents.** When you finish a sitting, tell Claude Code "add my test findings".
  It checks each one against what's already known and adds the new ones to
  `Dev/Claude-agents/plan/suggestions-example-website.md`. The coordinator agent reads that file at the start of each
  prompt and turns findings into tasks. Ideas count too, not just bugs: "I wish this page showed…" is worth writing
  down.
- *Optional* tests need something extra (Redis, Neo4j, a cloud account, VS Code).
- Work only on the **practice database `taskboard`**, never on a database that holds real data.
- Keep two windows side by side: PgVault on one half of the screen, the website (<http://127.0.0.1:5000/>) on the
  other.

### Words used here

| Word | Meaning |
|---|---|
| **Owner** | The PostgreSQL user PgVault signs in as, which owns the `taskboard` database. RLS doesn't apply to it |
| **Superuser** | `postgres` (or another superuser). PgVault asks for its password for a few setup steps, uses it once and doesn't save it |
| **RLS** | Row Level Security: rules in the database that decide which rows a role sees |
| **anon / authenticated** | The roles the website switches to: a visitor who isn't signed in, and a signed-in user |
| **Alice, Bob** | The practice users: `alice@example.com` / `alice-practice`, `bob@example.com` / `bob-practice` |

### Before you begin: known display problems

These were found on 2026-12-02 and are planned for PgVault 1.4.1 and 1.5.0. If you see them, nothing is wrong with
your setup; note them only if they look different from this list:

- The sidebar's scroll bar shows a solid black track.
- Advisors' summary says "1 errors" for one error.
- At the starting window size the sidebar needs scrolling to reach Keyboard Shortcuts.
- When the server can't be reached, the Overview shows the raw "connection timeout expired" message.
- The Backups page's database drop-down cuts off long names.
- The Table Editor's tabs (Data, Columns, … Used by) need the small arrows to reach the last ones.

---

## Part 0: Preparation (15 minutes)

### P-01 Install PgVault 1.4.0

- [ ] **Do:** download `PgVault-1.4.0-windows-x64-setup.exe` from the
  [releases page](https://github.com/10001111/pgvault-app/releases) and run it. If SmartScreen asks, choose
  **More info → Run anyway** (the setup isn't signed yet).
- **Expect:** PgVault starts. The sidebar's bottom-left corner reads **v1.4.0**. Your saved server and settings are
  still there (an upgrade keeps them).

### P-02 PostgreSQL is running

- [ ] **Do:** open **Project Overview** (Ctrl+1).
- **Expect:** the Server card says **Running** with **PostgreSQL 18.x**, and the status bar at the bottom shows
  `localhost:5432 · Running`.

### P-03 Know your passwords (don't write them here)

- [ ] You know the password of the user PgVault signs in as, and of the superuser `postgres`.

### P-04 Python is ready for the website

- [ ] **Do:** in PowerShell:

  ```powershell
  cd path\to\example-website
  .\.venv\Scripts\python -m pip install -r requirements.txt
  ```

- **Expect:** it ends without errors ("Requirement already satisfied" is fine).

---

## Part 1: Build the practice environment (30 minutes)

This part builds what every later part uses. Do it in order.

### S-01 Create the project and its database (Projects page)

- [ ] **Do:** sidebar → **Projects** → **Add project**. Name: `taskboard`. Main database: type `taskboard`. Folder:
  **Browse…** → the `example-website` folder. Leave Storage limit empty. Confirm.
- **Expect:** a note says the database "isn't on this server yet: PgVault creates it next"; the New database dialog
  opens with the name filled in; after **Create database** the project appears in the list with its database.
- [ ] **Do:** select the project → **Open project**.
- **Expect:** the link under the server picker reads `taskboard · taskboard`, with the project's colour square.

### S-02 Run Setup (auth and storage)

- [ ] **Do:** open **Database** (Ctrl+4). A banner says the database isn't set up; press **Set up…**. Enter the
  superuser (`postgres`) and its password. Read the preview (what Setup will change), then confirm.
- **Expect:** success in the status bar; the banner disappears. **Database → Roles** now lists `anon`,
  `authenticated` and `service_role`; **Authentication** shows an empty users table instead of the banner.

### S-03 Create the tables (SQL Editor)

- [ ] **Do:** **SQL Editor** (Ctrl+3). Open `example-website\database\01_schema.sql` in Notepad, copy all of it,
  paste it into the editor, press **Run** (or Ctrl+Enter).
- **Expect:** no error. The Table Editor's tree now has `public.announcements`, `public.lists`, `public.tasks`,
  each with RLS **on**.
- [ ] **Do:** the same for `02_seed.sql`.
- **Expect:** no error. **Authentication** lists `alice@example.com` and `bob@example.com`.
- [ ] **Do:** the same for `04_kanban_upgrade.sql` (the Kanban board's columns and trigger). Already set up before
  the board existed? Run only this file, then restart the website (S-05).
- **Expect:** no error. In the Table Editor, `public.tasks` has four new columns: `status`, `position`,
  `description`, `due_at`. Run the file a second time: still no error, and nothing changes (it's written to be
  safe to re-run).
- [ ] **Do:** the same for `05_profiles.sql` (a picture and a name for every account).
- **Expect:** no error. The tree has `public.profiles` (RLS **on**), with one row each for Alice and Bob.
- [ ] **Do:** the same for `06_avatar_presets.sql` (the drawn pictures).
- **Expect:** no error. `public.profiles` has a new column `avatar_preset`. Run it a second time: still no error.

### S-04 Connect the website (Project Overview → Copy .env line)

- [ ] **Do:** **Project Overview** → Connection card → **Copy .env line**. In the `example-website` folder, copy
  `.env.example` to `.env` and open it in Notepad. Paste over the `DATABASE_URL=` line and replace
  `YOUR_PASSWORD` with your database user's password. Make a secret key and paste it after `SECRET_KEY=`:

  ```powershell
  .\.venv\Scripts\python -c "import secrets; print(secrets.token_hex(32))"
  ```

- **Expect:** the pasted line looks like `DATABASE_URL=postgresql://<user>:YOUR_PASSWORD@localhost:5432/taskboard`
  before you put the password in. PgVault never copies the real password.

### S-05 Start the website

- [ ] **Do:** `.\.venv\Scripts\python backend\app.py` (leave this window open; Ctrl+C stops the website).
  Open <http://127.0.0.1:5000/>.
- **Expect:** the footer reads `Backend OK · database taskboard · PostgreSQL 18.x · Redis off`, with two
  announcements above.
- [ ] **Website:** sign in as Alice.
- **Expect:** Alice's lists **Homework** and **Groceries** as tabs. Each list is a board with three columns, To do,
  In progress and Done. Homework has five cards: one overdue (red), one counting down in hours (amber), one in
  Done. Sign out, sign in as Bob: only **Garage band**.
- [ ] **Website:** as Alice, drag a card to another column; open a card (click it) and change its priority; switch
  to **List** view and back; press the moon button for dark mode.
- **Expect:** each change stays after **Refresh**: the website saved it in PostgreSQL. If the page says the
  database needs the Kanban upgrade, run `04_kanban_upgrade.sql` (S-03).

### S-06 Optional: the automatic checks

- [ ] **Do:** in a second PowerShell window: `.\.venv\Scripts\python -m pytest tests -v`
- **Expect:** 9 passed.

---

## Part 2: Moving around PgVault (15 minutes)

### N-01 The sidebar and its groups

- [ ] **Do:** click each sidebar entry from top to bottom.
- **Expect:** every page opens without an error. The groups are: Project Overview, Table Editor, SQL Editor |
  Database, Authentication, Storage, Access | Advisors, Logs, Redis | Projects, Backups, Server, Project Settings,
  VS Code MCP, API Keys, Keyboard Shortcuts.

### N-02 Page shortcuts

- [ ] **Do:** press Ctrl+1 to Ctrl+9 in turn.
- **Expect:** 1 Project Overview, 2 Table Editor, 3 SQL Editor, 4 Database, 5 Authentication, 6 Storage,
  7 Access, 8 Advisors, 9 Logs. The pages from Redis down have no number.

### N-03 The server picker and the project link

- [ ] **Do:** open the server picker (top of the sidebar) and look at the entries; press Escape. Click the project
  link under it.
- **Expect:** each saved server with its project count, then **Add server…**. The link opens the Projects page.

### N-04 The compact widget (Ctrl+M)

- [ ] **Do:** press Ctrl+M, then on the widget **Open PgVault** (or Ctrl+M again). Then minimise the window.
- **Expect:** the window turns into a small status widget showing the server's state; minimising does the same.

### N-05 The global shortcut

- [ ] **Do:** click into the website (the browser in front), press Ctrl+M.
- **Expect:** PgVault comes to the front, from any app.

### N-06 Theme

- [ ] **Do:** **Project Settings** → Theme → **Dark**, then **Light**, then **Match Windows**.
- **Expect:** the change applies at once and is kept after a restart.

### N-07 Keyboard Shortcuts page

- [ ] **Do:** open **Keyboard Shortcuts**.
- **Expect:** the list includes Ctrl+M, Ctrl+Q, Ctrl+Enter (run), Ctrl+T (new query tab), Ctrl+W (close it),
  Ctrl+1…9.

---

## Part 3: Project Overview (Ctrl+1) (15 minutes)

### OV-01 The cards

- [ ] **Do:** open the page and read each card.
- **Expect:** **Server** (Running, version, service); **Connection** (host, port, user, database `taskboard`);
  **Security** ("RLS on 3 of 3 public tables in taskboard"; Advisors counts); **Most recent backup** ("No backups
  yet" until part 14); **Server storage** (a bar with `taskboard` named under it); **Schema changes**;
  **Databases**.

### OV-02 Copy URI

- [ ] **Do:** **Copy URI**, paste it into Notepad.
- **Expect:** `postgresql://<user>:YOUR_PASSWORD@localhost:5432/taskboard`. The placeholder, never the password.

### OV-03 Schema change tracking

- [ ] **Do:** Schema changes card → **Set up change tracking…** → superuser password.
- **Expect:** the card starts counting (Today / Last 24 hours / Last 7 days at 0).
- [ ] **Do:** SQL Editor → run `CREATE INDEX tasks_title_idx ON public.tasks (title);` then back to Overview →
  **Check now**.
- **Expect:** within 15 seconds (or at once with Check now) Today goes to 1, and the list shows the CREATE INDEX with
  the role that ran it. The status bar announces the change.
- [ ] **Do:** `DROP INDEX public.tasks_title_idx;` and check again.
- **Expect:** 2 changes.

### OV-04 Security card follows RLS

- [ ] Covered by DB-03: when RLS is off on a table, the card says "RLS on 2 of 3".

---

## Part 4: Table Editor (Ctrl+2) (30 minutes)

The Table Editor works **as the owner**, so RLS doesn't apply here: you see everyone's rows.

### TE-01 Browse and page

- [ ] **Do:** tree → `public` → `tasks`.
- **Expect:** nine rows from both users; the header shows `public.tasks`, the row range, the table's size and its
  share. Change **500 per page** to 100; **Previous**/**Next** stay greyed out (only one page).

### TE-02 Sort and filter (done by the server)

- [ ] **Do:** click the `title` column title; click again. Filter: column `done`, an operator, value `true` →
  **Filter**; then **Clear**.
- **Expect:** ascending, then descending; the filter leaves the done tasks only.

### TE-03 Edit a cell; the website follows

- [ ] **Do:** double-click the title "Milk" → type `Oat milk` → Enter.
- [ ] **Website:** as Alice, press **Refresh**.
- **Expect:** the website shows "Oat milk".

### TE-04 A boolean

- [ ] **Do:** double-click `done` on "Bread" → choose true. Open the table again from the tree to reload its rows.
- **Expect:** Bread's `status` changed to `done` by itself: the trigger from `04_kanban_upgrade.sql`.
- [ ] **Website:** Refresh. **Expect:** Bread is in the **Done** column, crossed out.

### TE-05 JSON is checked before it's saved

- [ ] **Do:** edit `details` of "Read chapter 3" to `{"priority": "low"` (missing brace).
- **Expect:** PgVault refuses it and says the JSON isn't valid. Nothing is saved.
- [ ] **Do:** enter `{"priority": "low"}`. **Website:** Refresh. **Expect:** the card's badge reads "Low".

### TE-06 NULL from the cell menu, refused by a constraint

- [ ] **Do:** right-click a `title` cell → set it to NULL.
- **Expect:** the server refuses (`title` is NOT NULL) and PgVault shows its message; the cell keeps its value.

### TE-07 Insert a row

- [ ] **Do:** **Insert row** in `public.lists`: `name` = `Created in PgVault`, `user_id` = Alice's id (copy it from
  `auth.users`: open that table, right-click her `id` cell → Copy).
- [ ] **Website:** Alice → Refresh. **Expect:** the new empty list. Bob doesn't see it.

### TE-08 Hold changes until Save: all or nothing

- [ ] **Do:** tick **Hold changes until Save**. In `tasks`, change two titles, then set one task's `title` to a
  201-character text (longer than the CHECK allows). **Save changes**.
- **Expect:** the save fails, naming the check constraint, and **none** of the three changes is saved (one
  transaction). **Discard** clears them.

### TE-09 Delete rows

- [ ] **Do:** select the "Created in PgVault" list row → **Delete rows** → confirm.
- [ ] **Website:** Refresh. **Expect:** the list is gone.

### TE-10 Copy into Excel, and Export CSV

- [ ] **Do:** select a few cells → Ctrl+C → paste into Excel (or Notepad). Right-click → copy rows with column names.
- **Expect:** they paste as separate cells (tab-separated).
- [ ] **Do:** **Export CSV…** → save `tasks.csv` → open it.
- **Expect:** every row of the table, not only the visible page.

### TE-11 The inspector tabs

- [ ] **Do:** with `public.tasks` open, visit each tab: Columns, Constraints, Indexes, Triggers, Referenced by,
  Used by, Sequences, DDL.
- **Expect:** Constraints lists the primary key, the two foreign keys and the CHECK; Indexes lists `tasks_pkey`
  and `tasks_user_id_idx` (no index on `list_id`: see AD-02); DDL shows the CREATE TABLE.
- [ ] **Do:** open `public.lists` → **Referenced by**. **Expect:** `tasks.list_id`.
- [ ] **Do:** `public.lists` → **Used by**. **Expect:** the policy `tasks_own` (its EXISTS uses `lists`) and the
  foreign key from `tasks`, with which of them would stop a plain DROP.

### TE-12 The owner sees password hashes; MCP never will

- [ ] **Do:** open `auth.users`.
- **Expect:** `encrypted_password` holds bcrypt hashes starting with `$2a$`. You see them because you're the owner.
  Compare with MC-07, where an AI assistant gets `********`.

### TE-13 The board's columns: a CHECK and the trigger, the other way round

- [ ] **Do:** set `status` of "Oat milk" (TE-03 renamed Milk) to `archived`.
- **Expect:** refused, naming `tasks_status_check`: only `todo`, `doing` and `done` are allowed.
- [ ] **Do:** set it to `doing`. **Website:** Refresh. **Expect:** Oat milk is in **In progress**.
- [ ] **Do:** set `status` of "Bread" (Done since TE-04) back to `todo`, then open the table again from the tree.
- **Expect:** its `done` is now false: the trigger works in both directions.
- [ ] **Do:** set `due_at` of "Oat milk" to a time ten minutes from now (for example `2026-12-03 18:30:00+00`, with your
  own date and time). **Website:** Refresh. **Expect:** Oat milk counts down from about 00:10:00, in amber.

---

## Part 5: SQL Editor (Ctrl+3) (35 minutes)

Open `database\03_practice_queries.sql` in Notepad and paste it into a tab. Select one query at a time and **Run**:
only the selection runs.

### SQ-01 Run as: Owner

- [ ] **Do:** Run as **Owner (no RLS)** → query A.
- **Expect:** all six tasks with both users' emails.

### SQ-02 Run as: an authenticated user

- [ ] **Do:** Run as **authenticated user** → pick `alice@example.com` → query B.
- **Expect:** only Alice's four tasks: exactly what the website shows her.
- [ ] **Do:** pick Bob → run B again. **Expect:** Bob's two.

### SQ-03 Run as: anon

- [ ] **Do:** Run as **anon** → query C, then D.
- **Expect:** C returns the announcements; D fails with "permission denied for table lists".

### SQ-04 RLS refuses a write into someone else's list

- [ ] **Do:** follow query E's comment: as Owner, find Bob's list id; then as Alice insert a task into it.
- **Expect:** "new row violates row-level security policy for table tasks".

### SQ-05 Errors point at the line

- [ ] **Do:** run `SELECT titel FROM public.tasks;`
- **Expect:** the server's error, its hint ("Perhaps you meant … title"), and the line and column marked.

### SQ-06 Explain and Explain analyze

- [ ] **Do:** select query F → **Explain**, then **Explain analyze**.
- **Expect:** a plan with a scan on `tasks`; Explain analyze adds actual times. It's rolled back, so nothing changes.

### SQ-07 A transaction across runs, invisible to the website until Commit

- [ ] **Do:** as Owner, run `BEGIN;` then `UPDATE public.tasks SET title = 'Uncommitted' WHERE title = 'Bread';`
- **Expect:** **Commit** and **Rollback** appear.
- [ ] **Website:** Alice → Refresh. **Expect:** still "Bread": other connections don't see uncommitted changes.
- [ ] **Do:** **Rollback**. **Expect:** the change is gone, and the website still shows "Bread".

### SQ-08 Read-only tab

- [ ] **Do:** tick **Read-only** → run `DELETE FROM public.tasks;`
- **Expect:** refused (read-only transaction). Nothing deleted. Untick it.

### SQ-09 Cancel a long query

- [ ] **Do:** run `SELECT pg_sleep(60);` → press **Cancel** after a few seconds.
- **Expect:** "canceling statement due to user request"; the editor is usable again.

### SQ-10 Tabs, project labels and shortcuts

- [ ] **Do:** Ctrl+T (new tab), type `SELECT 1`, Ctrl+Enter, Ctrl+W.
- **Expect:** each tab is labelled like "Query 2 · taskboard" with the project's colour.

### SQ-11 Snippets and templates

- [ ] **Do:** write `SELECT count(*) FROM public.tasks WHERE done;` → **Save** (name it "Done tasks"). **New**,
  then pick the snippet from the list. **Templates** → pick one.
- **Expect:** the snippet is kept after a restart; the template fills the editor.

### SQ-12 History (off by default)

- [ ] **Do:** History tab → tick **Keep a history of SQL run here** → run two queries → look at History → **Clear
  history** → untick.
- **Expect:** history only while it's on. It's off by default because queries can hold secrets.

### SQ-13 Results: copy and export

- [ ] **Do:** run query A → select cells → Ctrl+C; **Export CSV…**.
- **Expect:** tab-separated cells; a CSV of the result.

### SQ-14 A dangerous statement lists its dependents first

- [ ] **Do:** type `DROP TABLE public.lists;` → **Run**.
- **Expect:** a confirmation lists what depends on `lists` (the foreign key from `tasks`, the policy `tasks_own`)
  and what would stop the DROP. **Cancel it.** Don't drop.

---

## Part 6: Database (Ctrl+4) (25 minutes)

### DB-01 Tables, RLS and Space used

- [ ] **Do:** Tables tab.
- **Expect:** each table with RLS on/off and a **Space used** meter.

### DB-02 Policies

- [ ] **Do:** Policies tab.
- **Expect:** `announcements_read`, `lists_own`, `tasks_own`, with their roles and USING / WITH CHECK expressions.

### DB-03 Turn RLS off and watch the website leak (then fix it)

- [ ] **Do:** Tables → select `public.lists` → **Disable RLS** → read the warning → confirm.
- [ ] **Website:** Alice → Refresh.
- **Expect:** Alice now sees Bob's **Garage band** list, with no tasks (tasks still have RLS on). **Don't delete
  it.** This is the leak RLS prevents.
- [ ] **Do:** Advisors (Ctrl+8) → **Run checks**.
- **Expect:** two errors on `public.lists`: "RLS disabled on an exposed table" and "Policies exist but RLS is
  disabled". Project Overview's Security card says "RLS on 2 of 3".
- [ ] **Do:** back on Database → **Enable RLS** on `public.lists`. **Website:** Refresh. **Expect:** Garage band is
  gone again; the Advisors errors disappear after Run checks.

### DB-04 Create a policy from a template, then delete it

- [ ] **Do:** Policies → **New policy** → table `public.announcements`, pick a template (for example a read policy
  for `authenticated`) → **Create policy**. Then select it → **Delete policy**.
- **Expect:** it appears in the list, then goes. The website is unaffected (`announcements_read` already allows
  reads).

### DB-05 Roles, functions, extensions

- [ ] **Do:** Roles tab; Functions tab → select `auth.uid` → **View source**; Extensions tab.
- **Expect:** `anon`, `authenticated`, `service_role`; the source of `auth.uid()` reading `request.jwt.claims`;
  `pgcrypto` installed in `extensions`.

### DB-06 Run Setup again (and what it re-grants)

- [ ] **Do:** **Run Setup again…** → superuser password.
- **Expect:** it adds only what's missing and leaves RLS as you set it. It also gives `anon` its table rights in
  `public` again, including those `01_schema.sql` revoked. So SQ-03's query D now returns **0 rows** instead of
  "permission denied": RLS (no anon policy) still keeps the rows hidden.
- [ ] **Optional:** put the stricter rights back: `REVOKE ALL ON public.lists, public.tasks FROM anon;`

---

## Part 7: Authentication (Ctrl+5) (20 minutes)

The website signs users in against the same `auth.users` table this page manages.

### AU-01 The users

- [ ] **Expect:** Alice and Bob, with their created and last-sign-in times. After S-05, Alice's last sign-in is set.

### AU-02 Add a user in PgVault, sign in on the website

- [ ] **Do:** **Add user** → `carol@example.com` with a password of 8+ characters.
- [ ] **Website:** sign in as Carol. **Expect:** it works; Carol has no lists yet. Add a list "Carol's list".
- [ ] **Do:** Table Editor → `public.lists`. **Expect:** Carol's list, with her `user_id`.

### AU-03 Sign up on the website, see it in PgVault

- [ ] **Website:** sign out → **Create account** with `dave@example.com`.
- [ ] **Do:** Authentication → refresh. **Expect:** Dave is listed.

### AU-04 Test sign-in

- [ ] **Do:** select Alice → **Test sign-in** with `alice-practice`, then with a wrong password.
- **Expect:** success, then failure.

### AU-05 Reset password

- [ ] **Do:** select Bob → **Reset password** → a new one.
- [ ] **Website:** sign in as Bob with `bob-practice` → refused; with the new one → works.
- [ ] **Website:** sign out. **Expect:** the sign-in card's practice users read `bob@example.com` / *password
  changed*: PgVault changed the hash without telling the website, and nobody can read a hash back.
- [ ] **Website:** sign in as Bob with the new password, then sign out. **Expect:** the hint now shows the new
  password: on a practice account, a successful sign-in saves a readable copy.
- [ ] **Do:** Table Editor → `auth.users` → Bob's `raw_user_meta_data`. **Expect:** a `practice_password` key.
- [ ] **Do:** reset it back to `bob-practice`, so the other tests in this document match.

### AU-06 Ban

- [ ] **Do:** select Dave → **Ban** → confirm.
- [ ] **Website:** sign in as Dave. **Expect:** "This account is banned for now." (The website checks
  `banned_until`, which Ban sets.)

### AU-07 Open SQL as user

- [ ] **Do:** select Alice → **Open SQL as user**.
- **Expect:** the SQL Editor with Run as = authenticated user = Alice. Run query B: Alice's rows only.

### AU-08 Delete a user (their data goes too)

- [ ] **Do:** select Carol → **Delete user** → confirm.
- [ ] **Do:** Table Editor → `public.lists`. **Expect:** Carol's list is gone (ON DELETE CASCADE).

### AU-09 A profile: picture and name, protected by RLS

- [ ] **Website:** as Alice, click her name in the top bar → **Your profile**. **Expect:** no **Upload a picture**
  button, and a note that Alice and Bob can only use the drawings. Click the **owl**, change the name to
  `Alice Example` → **Save name**.
- **Expect:** the owl and the new name appear in the top bar at once, and stay after a reload.
- [ ] **Website:** sign out, **Create account** `erin@example.com` / `erin-practice-1`, open **Your profile** and
  upload a picture (any photo). **Expect:** it shows in the top bar. Only Erin can see it.
- [ ] **Do:** Table Editor → `public.profiles`. **Expect:** Alice's row has `display_name` = `Alice Example`,
  `avatar_preset` = `owl` and no `avatar`; Erin's row has `avatar` bytes (bytea) with `avatar_type` = `image/jpeg`
  (the browser made it a 256 × 256 JPEG first).
- [ ] **Do:** SQL Editor, Run as **authenticated user = Bob**: `SELECT user_id, display_name FROM public.profiles;`
- **Expect:** only Bob's row: RLS hides Alice's and Erin's profiles from him.
- [ ] **Do:** Table Editor → set Erin's `avatar_type` to `image/gif`. **Expect:** refused by a CHECK constraint.
  Set Alice's `avatar_preset` to `dragon`. **Expect:** refused too (`profiles_avatar_preset_check`).

### AU-10 Change an email on the website, see it in PgVault

- [ ] **Website:** as Alice, **Your profile** → Email `alice.new@example.com`, a wrong password → **Change email**.
- **Expect:** refused: the email can't change without the current password.
- [ ] **Website:** the same with `alice-practice`. **Expect:** "Email changed"; the top bar shows the new email.
- [ ] **Do:** Authentication → refresh. **Expect:** Alice is listed as `alice.new@example.com`. **Test sign-in**
  with the new email and `alice-practice` works.
- [ ] **Website:** sign out. **Expect:** the sign-in card's practice users now read `alice.new@example.com` /
  `alice-practice`: the hint comes from the database. Sign in with the new email.
- [ ] **Do:** change it back to `alice@example.com` the same way, so the other tests in this document match.
- **Note:** if you keep a different email, use it wherever this document says `alice@example.com`.

### AU-11 Change a password on the website, check it in PgVault

- [ ] **Website:** as Alice, **Your profile** → Password: current `alice-practice`, new `alice-changed-1`, and
  `alice-changed-2` in "again" → **Change password**. **Expect:** "The two new passwords aren't the same."
- [ ] **Website:** the same with a wrong current password and both new ones `alice-changed-1`. **Expect:** refused:
  "Your current password isn't right".
- [ ] **Website:** the same with `alice-practice` as the current one. **Expect:** "Password changed", and the three
  boxes empty.
- [ ] **Do:** Authentication → select Alice → **Test sign-in** with `alice-practice`, then with `alice-changed-1`.
  **Expect:** failure, then success.
- [ ] **Do:** Table Editor → `auth.users`. **Expect:** Alice's `encrypted_password` is a new `$2a$...` hash (PgVault
  may hide it as a secret column), and `updated_at` is just now.
- [ ] **Website:** sign out. **Expect:** the practice users read Alice's email / `alice-changed-1`.
- [ ] **Do:** change it back to `alice-practice` the same way. **Expect:** the hint shows `alice-practice` again,
  and Alice's `raw_user_meta_data` no longer has a `practice_password` key.

---

## Part 8: Storage (Ctrl+6) (15 minutes)

The website doesn't use files, so this part is PgVault only.

### ST-01 A bucket

- [ ] **Do:** **New bucket** → `avatars`.
- **Expect:** the bucket is listed, with a Space used meter. Table Editor → `storage.buckets` has its row.

### ST-02 Upload, download, delete

- [ ] **Do:** **Upload** a small picture → **Download** it somewhere else → compare → **Delete** it.
- **Expect:** `storage.objects` gets a row, then loses it. **Open folder** shows the file on disk while it exists.

### ST-03 Storage limit

- [ ] **Do:** **Storage limit…** → the smallest limit it accepts (for example `1 MB`) → upload a file larger than
  that.
- **Expect:** the meter turns red and the bucket is listed as over its limit, but uploads still work (a limit warns,
  it doesn't block). Advisors → Run checks: a storage warning. Remove the limit afterwards.

### ST-04 The storage folder's disk

- [ ] **Expect:** the **Storage folder** bar: this project's files in its colour, other files, free space.

---

## Part 9: Access (Ctrl+7) (25 minutes)

Who can read what, worked out from grants, role membership and RLS. It reads the catalog, never rows.

### AC-01 Build

- [ ] **Do:** **Build**.
- **Expect:** the line under the buttons says the graph is built; the Role list fills.

### AC-02 What a role can reach

- [ ] **Do:** "Show what a role can reach" → Role `authenticated`.
- **Expect:** `public.lists`, `public.tasks`, `public.announcements` with "How" and what RLS leaves; **not**
  `auth.users`. Pick a result: the Path box lists numbered steps with reasons.
- [ ] **Do:** Role `anon`. **Expect:** `public.announcements` (read); no lists or tasks after S-03 (or "0 rows
  under RLS" after DB-06).

### AC-03 Who can reach a secret column

- [ ] **Do:** "Show who can reach a table or column" → `auth.users.encrypted_password`.
- **Expect:** the column is flagged as secret. Not `anon`, not `authenticated`. You will see the owner and
  superusers, and, once part 16 has created it, `pgvault_backup` (by design: it backs up everything, and Advisors
  explains it).
- **Watch for `pgvault_mcp` here.** If `pgvault_mcp` can reach this column, your server still has the old
  `pg_read_all_data` membership (BACKLOG item 18). Fix it with VS Code MCP → **Update read-only access…**
  (MC-03), then **Refresh**. If PgVault says the membership comes through another role, it names that role:
  revoke it as a superuser, as PgVault's message explains, and run the update again.

### AC-04 A dangerous grant shows up (then remove it)

- [ ] **Do:** SQL Editor (Owner): `GRANT SELECT ON auth.users TO authenticated;` → Access → **Refresh** → check AC-03
  again; Advisors → Run checks.
- **Expect:** `authenticated` can now reach `auth.users`; Advisors: **"auth.users is readable by API roles"**
  (error).
- [ ] **Do:** `REVOKE SELECT ON auth.users FROM authenticated;` → Refresh, Run checks. **Expect:** both back to
  normal.

### AC-05 Cancel

- [ ] **Do:** **Refresh** → **Cancel** at once.
- **Expect:** the previous graph stays.

### AC-06 *Optional:* Send to Neo4j

- [ ] **Do:** after NE-01 (part 21): **Send to Neo4j** → in Neo4j, run a query from **Cypher queries for Neo4j**
  (**Copy**).
- **Expect:** a count of what was sent; only names, kinds and flags, never rows or hashes.

---

## Part 10: Advisors (Ctrl+8) (15 minutes)

### AD-01 Run the checks

- [ ] **Do:** **Run checks**.
- **Expect:** no errors; INFO *Foreign key without an index* on `public.tasks` (the lesson built into
  `01_schema.sql`); INFO *RLS enabled but no policies* on `storage.buckets` and `storage.objects` (normal after
  Setup: nobody but the owner may use storage until you add policies).

### AD-02 Fix the lesson and check again

- [ ] **Do:** select the foreign-key finding and read the how-to-fix note. SQL Editor (Owner):
  `CREATE INDEX tasks_list_id_idx ON public.tasks (list_id);` → Advisors → **Run checks**.
- **Expect:** the finding is gone. Project Overview's Schema changes counts the CREATE INDEX (if OV-03 is done).

### AD-03 The filter

- [ ] **Do:** the level filter (All / errors / warnings / suggestions).
- **Expect:** the table shows only that level.

### AD-04 Errors appear and clear

- [ ] Covered by DB-03 (RLS off) and AC-04 (auth.users readable): each error appears after the change and goes after
  the fix.

### AD-05 *Optional:* Redis checks

- [ ] After RE-01: Run checks. **Expect:** Redis findings for the linked Redis (for example no password, no memory
  limit), each with the command to fix it, which PgVault never runs.

---

## Part 11: Logs (Ctrl+9) (10 minutes)

### LG-01 PgVault activity

- [ ] **Do:** PgVault activity tab.
- **Expect:** lines for what you did (Enabled RLS, Created policy, …), each with local time and UTC offset. No
  passwords anywhere.

### LG-02 Live connections, including the website's

- [ ] **Website:** Testing tools → **Run a slow query (20 seconds)**.
- [ ] **Do:** Logs → **Connections** tab (refresh within 20 seconds).
- **Expect:** a connection with application `taskboard-example`, its query `SELECT pg_sleep($1)`, and the user
  shown as the **owner** (the website logs in as the owner, then switches to `anon` with SET ROLE, which doesn't
  change the login name).

---

## Part 12: Server (20 minutes)

### SV-01 Activity: sessions grouped by project

- [ ] **Do:** Server → **Activity**.
- **Expect:** sessions grouped by project with a Project column and colour squares; PgVault's own connections are
  among them.

### SV-02 Cancel the website's query

- [ ] **Website:** **Run a slow query (20 seconds)**.
- [ ] **Do:** Activity → **Refresh** → select the `taskboard-example` session → **Cancel query**.
- **Expect:** the website says "Stopped after N s: The database cancelled the query…".

### SV-03 End a session

- [ ] **Website:** run the slow query again. **Do:** select it → **End session…** → confirm.
- **Expect:** the website reports a failure (the connection was closed); the next website action works again (each
  request opens a new connection).

### SV-04 Locks: who is blocking whom

- [ ] **Do:** SQL Editor (Owner): `BEGIN;` then `UPDATE public.tasks SET done = done WHERE title = 'Read chapter 3';`
  (don't commit).
- [ ] **Website:** Alice → drag "Read chapter 3" to **Done**. The card moves on the page, but the save waits:
  the website's UPDATE is queued behind your lock.
- [ ] **Do:** Server → **Locks** → Refresh.
- **Expect:** the website's session (`taskboard-example`) waits, and your SQL Editor session is named as the
  blocker.
- [ ] **Do:** SQL Editor → **Rollback**. **Expect:** the website's save finishes at once, and Refresh shows the card
  in Done. (If you wait more than 30 seconds,
  the website gives up by itself: its `statement_timeout`.)

### SV-05 Configuration

- [ ] **Do:** Configuration tab → filter `statement_timeout`, then `max_connections`.
- **Expect:** each setting's value and when a change takes effect (at once, on reload, on restart).

---

## Part 13: Projects (30 minutes)

### PR-01 The project list

- [ ] **Expect:** `taskboard` with its main database, folder and Space used meter. Right-click → **Colour of …** →
  pick a colour; the sidebar's square and the SQL Editor tabs follow.

### PR-02 Server storage and growth

- [ ] **Expect:** the **Server storage** bar with `taskboard` named; **Growth (7 days)** (figures appear after
  PgVault has kept a few days of sizes).

### PR-03 A storage limit that's too small

- [ ] **Do:** select the project → **Limit…** (or Edit) → `1 MB`.
- **Expect:** the meter turns red and the project is listed as over its limit; Advisors warns; the compact widget
  (Ctrl+M) shows a red storage line; a tray notification appears once. Nothing is blocked. Remove the limit
  afterwards.

### PR-04 SQL tasks

- [ ] **Do:** **SQL tasks** → "Row counts by table".
- **Expect:** a read-only query opens in the SQL Editor; it lists `tasks`, `lists`, … with row counts.

### PR-05 Add a second database to the project

- [ ] **Do:** **Add database…** → `taskboard_test`.
- **Expect:** it appears under the project and becomes the open database. Switch back to `taskboard` (click it,
  **Open project**).

### PR-06 Copy database (and point the website at the copy)

- [ ] **Do:** Databases on the server → select `taskboard` → **Copy database…** → target name `taskboard_copy`.
- **Expect:** a fit check before it runs; then the copy appears, listed under the project.
- [ ] **Do:** stop the website (Ctrl+C), change `.env` to end in `/taskboard_copy`, start it, sign in as Alice.
- **Expect:** the same lists and tasks. Add a task; it exists only in the copy (check both databases in the Table
  Editor). Put `.env` back to `/taskboard` and restart.

### PR-07 Rename, change owner, drop

- [ ] **Do:** select `taskboard_test` → **Rename…** → `taskboard_scratch`. Then **Change owner…** (keep it if you
  have only one suitable role). Then **Drop…** → confirm.
- **Expect:** rename works (it's refused while someone is connected to that database); drop takes a safety backup
  first, then removes the database, and the project no longer lists it.

### PR-08 Every server, reports

- [ ] **Do:** **Every server…**; **Copy report** (paste in Notepad); **Export CSV…**.
- **Expect:** every project on every saved server; the report lists each project and database with size, limit,
  share and growth.

### PR-09 A stale project

- [ ] **Do:** Edit the project → set Folder to a folder that doesn't exist → save.
- **Expect:** the project is flagged stale, with the reason. PgVault never changes it by itself. Put the folder back.

---

## Part 14: Backups (30 minutes)

### BK-01 Create a full backup

- [ ] **Do:** Database `taskboard`, full, custom format, **Include Storage files** ticked → **Create backup**.
- **Expect:** the backup is listed under the project's group; it was read back before it counted; a `.zip` of the
  Storage files lies beside it. Project Overview → Most recent backup shows it.

### BK-02 Other kinds

- [ ] **Do:** a **schema only** backup, and a **plain SQL** backup.
- **Expect:** both listed. **Open folder** → open the plain `.sql` in Notepad: CREATE TABLE statements, then data.

### BK-03 Back up roles

- [ ] **Do:** **Back up roles…** → superuser password if asked.
- **Expect:** a roles backup in its own group (`pg_dumpall --globals-only`: roles, no data).

### BK-04 Disaster drill: lose data, restore into a new database

- [ ] **Website:** as Alice, delete **all** her tasks.
- [ ] **Do:** select the backup from BK-01 → **Restore…** → into a **new** database `taskboard_restored`.
- **Expect:** a safety note, then the new database. Table Editor on `taskboard_restored` → `public.tasks`: Alice's
  tasks are back there.
- [ ] **Do:** point the website at `taskboard_restored` (as in PR-06). **Expect:** Alice's tasks are back. Point it
  back to `taskboard` afterwards.

### BK-05 Restore over the existing database

- [ ] **Do:** stop the website (so nothing is connected). Restore the BK-01 backup into the existing `taskboard`.
- **Expect:** PgVault takes a safety backup of `taskboard` first, then restores. Start the website: Alice's tasks
  are back in `taskboard`.

### BK-06 The backup folder's disk

- [ ] **Expect:** the **Backup folder storage** bar: this project's backups, other backups, free space.

---

## Part 15: Project Settings (15 minutes)

### PS-01 Look, don't break

- [ ] **Expect:** connection fields (host, port, user), the PostgreSQL bin folder, backup and storage folders with how
  full each disk is, Theme, the global shortcut, the tray options, the update check, Neo4j (off), **Server size…**.

### PS-02 Tray behaviour

- [ ] **Do:** tick **Closing this window keeps PgVault running in the tray** → **Save settings** → close the window.
- **Expect:** PgVault keeps running in the tray; Ctrl+M or the tray icon brings it back; **Ctrl+Q** quits for real.

### PS-03 Start minimised

- [ ] **Do:** tick **Start minimized** → Save → quit and start PgVault. **Expect:** it opens as the compact widget.
  Untick it.

### PS-04 Change the global shortcut

- [ ] **Do:** change the keys (for example Ctrl+Alt+P) → Save → test from the browser. Put Ctrl+M back.

### PS-05 Server size

- [ ] **Do:** **Server size…** → type a size (for example 20 GB).
- **Expect:** Projects' Server storage bar now shows free space against that size.

### PS-06 Things not to press today

- [ ] Leave **Remove server…** and **Forget saved password** alone unless you mean it. *(Optional: Forget saved
  password → restart → PgVault asks for the password → enter it.)*

---

## Part 16: VS Code MCP (30 minutes)

PgVault's MCP server lets an AI assistant (VS Code's Copilot Chat, or Claude Code) use PgVault's tools. This part
sets it up for the `taskboard` project.

### MC-01 Status

- [ ] **Expect:** Connection status **Disconnected** ("VS Code has not started the PgVault MCP server").

### MC-02 Read-only access

- [ ] **Do:** **Set up read-only access…** → superuser password.
- **Expect:** the role `pgvault_mcp` is created (its password goes to the keyring); the page says the SQL tools sign
  in as `pgvault_mcp`.

### MC-03 Update read-only access (after new tables)

- [ ] **Do:** **Update read-only access…** → **Check access**.
- **Expect:** success, written to the activity log (Logs). The check reports no secret column reachable.

### MC-04 Require an API key

- [ ] **Expect:** **Require an API key (recommended)** is ticked. Leave it on.

### MC-05 Save the configuration into the project

- [ ] **Do:** **Save to VS Code workspace…** → it should open in the `example-website` folder → save.
- **Expect:** `example-website\.vscode\mcp.json`, which asks for the key (`${input:pgvault-mcp-key}`) and holds no
  key itself. **Copy configuration** gives the same text.

### MC-06 Start it from VS Code

- [ ] **Do:** after AK-02 (you need a key): open the `example-website` folder in VS Code → open `.vscode\mcp.json` →
  **Start** on the `pgvault` server → paste the key.
- **Expect:** PgVault's MCP page turns **Connected**.

### MC-07 Ask the assistant (read)

- [ ] **Do:** in VS Code's chat (agent mode), ask: "Use pgvault to list the tables in the taskboard database", then
  "Show the columns of auth.users", then "Query email and encrypted_password from auth.users".
- **Expect:** the tables; the columns; and `encrypted_password` comes back as `********`. Secret columns are
  masked whoever asks.
- [ ] **Do:** "How many rows are in public.tasks?"
- **Expect:** **0**. That's correct: `pgvault_mcp` obeys RLS, and no policy lets it see tasks (the policies are for
  `authenticated`). Access → Role `pgvault_mcp` shows the same. *(If you want the assistant to read tasks, that's a
  decision: `CREATE POLICY tasks_mcp_read ON public.tasks FOR SELECT TO pgvault_mcp USING (true);` lets it read
  every user's tasks.)*

### MC-08 Write access (set up)

- [ ] **Do:** **Set up write access…** → superuser password.
- **Expect:** the role `pgvault_writer` is created. It may write nothing until AK-05.

### MC-09 *Optional:* Redis read-only access

- [ ] After RE-01: **Set up Redis read-only access…** → pick the link, admin login, patterns `taskboard:*`.
- **Expect:** the `pgvault_mcp` Redis user is created; a warning if the Redis `default` user has no password.

---

## Part 17: API Keys (30 minutes)

### AK-01 Show keys and databases

- [ ] **Do:** **Show keys**; **Show databases**.
- **Expect:** the keys table (empty at first); the databases with "Readable by API keys" and "Writable tables",
  `taskboard` first under its project.

### AK-02 Make taskboard readable, then create a read key

- [ ] **Do:** select `taskboard` → **Make readable…** → superuser password.
- **Expect:** `taskboard` is readable by keys.
- [ ] **Do:** **Create key…** → Name `taskboard-vscode`, scope **Read**, database `taskboard`, expires in 30 days →
  **Create** → **Copy key** → **Done**.
- **Expect:** the key (`pgv_…`) is shown **once**. Afterwards the list shows its name, ID, scope and expiry, never
  the key. Keep it only in VS Code's prompt (MC-06), not in a file.

### AK-03 The key limits the databases

- [ ] **Do:** ask the assistant to query the `postgres` database's tables, or another database not on the key.
- **Expect:** refused: the key covers `taskboard` only.

### AK-04 A read key can't write

- [ ] **Do:** ask the assistant: "Mark the task 'Read chapter 3' as done."
- **Expect:** it has no write tools (or the call is refused). Nothing changes on the website.

### AK-05 Allow writes on one table, with a read-and-write key

- [ ] **Do:** select `taskboard` → **Allow writes…** → **Choose tables…** → `public.tasks` only → superuser password.
- **Expect:** PgVault warns that RLS is on in `tasks` and no policy lets `pgvault_writer` change a row, so writes
  will change nothing. That's PgVault's rule: the writer obeys RLS, and PgVault never adds policies for you.
- [ ] **Do:** decide to allow it for practice: SQL Editor (Owner):
  `CREATE POLICY tasks_mcp_write ON public.tasks FOR ALL TO pgvault_writer USING (true) WITH CHECK (true);`
- [ ] **Do:** **Create key…** → `taskboard-write`, scope **Read and write**, `taskboard`, 30 days. Restart the MCP
  server in VS Code with this key.
- [ ] **Do:** ask: "Find the id of the task 'Read chapter 3' in public.tasks, then update its done column to true."
- **Expect:** the assistant uses `pgvault_update_rows` by primary key.
- [ ] **Website:** Alice → Refresh. **Expect:** "Read chapter 3" is in the **Done** column. The assistant only
  changed `done`; the trigger moved the card (`status = 'done'`).

### AK-06 The audit log

- [ ] **Do:** **Load audit log** → filter by key `taskboard-write`.
- **Expect:** the update: key, database, table, action, primary key, time. Table Editor →
  `pgvault_audit.data_writes` has the same row.

### AK-07 Revoke

- [ ] **Do:** select `taskboard-write` → **Revoke…** → confirm. Ask the assistant anything.
- **Expect:** the next call is refused. The key's status reads revoked.

### AK-08 *Optional:* the backup tool

- [ ] **Do:** create a key with **Backups (pgvault_backup)** ticked; ask: "Back up the taskboard database."
- **Expect:** a new file in the backup folder; the reply says the rows of tables with secret columns (`auth.users`)
  were left out. The Backups page lists it.

### AK-09 *Optional:* Read linked Redis servers

- [ ] After RE-01 and MC-09: a key with **Read linked Redis servers**; ask: "Scan the taskboard Redis for keys
  matching taskboard:*".
- **Expect:** `taskboard:visits` and `taskboard:announcements`, with types and TTLs.

---

## Part 18: Redis (optional, 25 minutes)

You need a Redis on this computer: Docker (`docker run -d --name redis -p 6379:6379 redis:7`) or Memurai.

### RE-01 Link Redis to the project

- [ ] **Do:** Projects → select `taskboard` → Redis card → **Find Redis…** → pick `127.0.0.1:6379` (or **Add by
  hand…**). **Copy** its `.env` line.
- **Expect:** the link is listed as `127.0.0.1:6379/0` with a word from the last check.
- [ ] **Do:** paste the line into the website's `.env` as `REDIS_URL=...` (put the password in if your Redis has
  one) → restart the website.
- **Expect:** the terminal prints "Redis: connected."; the website's footer says "Redis on" and shows the visit
  count.

### RE-02 The Overview's Redis card

- [ ] **Expect:** version, uptime, memory used against its limit, keys per database, clients, persistence.

### RE-03 Browse the website's keys

- [ ] **Do:** reload the website a few times. Redis page → Database 0 → Pattern `taskboard:*` → **Scan**.
- **Expect:** `taskboard:visits` (string, no expiry) and `taskboard:announcements` (string, TTL under 60 s).
  Pick each: the value (a number; JSON, formatted). Scan again after a minute: the announcements key has expired
  until the website reads them again.

### RE-04 Secret-looking keys stay hidden

- [ ] **Do:** `docker exec redis redis-cli SET taskboard:api_token practice` → Scan → pick it.
- **Expect:** the value is hidden until you press **Show**; **Copy key name** is the only copy.

### RE-05 Redis advisors

- [ ] Covered by AD-05.

---

## Part 19: Keyboard drills (10 minutes)

Do each drill with the keyboard only.

- [ ] **KB-01** Ctrl+3 → type `SELECT now();` → Ctrl+Enter → Ctrl+T → Ctrl+W.
- [ ] **KB-02** Ctrl+2 → Tab through the filter controls → reach the grid → arrow keys → Ctrl+C.
- [ ] **KB-03** Ctrl+8 → Tab to **Run checks** → Space.
- [ ] **KB-04** Ctrl+M twice (widget and back), then Ctrl+Q and start PgVault again.
- **Expect:** a visible focus ring everywhere; nothing needs the mouse.

---

## Part 20: Cloud servers (optional, 30 minutes)

With a free Neon or Supabase project.

- [ ] **CL-01** Server picker → **Add server…** → paste the provider's connection string.
  **Expect:** it's split into fields; the password goes to the keyring; TLS is verified (`verify-full`).
- [ ] **CL-02** Open Database, Access, Advisors and VS Code MCP while the cloud server is picked.
  **Expect:** what needs a superuser or this computer (**Set up…**, Access's Build, Send to Neo4j, Redis) is greyed
  out, with a line saying why.
- [ ] **CL-03** Projects → **Copy database…** from local `taskboard` to the cloud server.
  **Expect:** "Waking the database…" if the server was asleep; checksums; managed schemas skipped.
- [ ] **CL-04** Switch back to the local server with the picker.

---

## Part 21: Neo4j (optional, 20 minutes)

- [ ] **NE-01** Project Settings → Neo4j → tick "Send graphs to a Neo4j on this computer" → **Find Neo4j** (Neo4j
  Desktop) or type `bolt://localhost:7687` → password → **Test connection** → Save.
- [ ] **NE-02** Access → Build → **Send to Neo4j** (AC-06) → run the copied Cypher queries in Neo4j.

---

## Part 22: Clean-up (10 minutes)

- [ ] Revoke the practice API keys (API Keys → Revoke…).
- [ ] Delete `example-website\.vscode\mcp.json` if you don't want VS Code to start PgVault's MCP server there.
- [ ] Drop the practice copies: `taskboard_copy`, `taskboard_restored` (Projects → Drop…).
- [ ] Optional policies you added: `DROP POLICY tasks_mcp_write ON public.tasks;` (and `tasks_mcp_read` if made).
- [ ] *Redis:* VS Code MCP → **Remove access…**; Projects → Redis card → **Remove**.
- [ ] Keep `taskboard` itself for next time. To start completely fresh: drop it and repeat part 1.

---

## Appendix A: Test log

Copy this table into a new file (or a spreadsheet) for each run, for example `docs/test-runs/2026-12-03.md`.
Then tell Claude Code "add my test findings" so the failures and ideas reach the PgVault agents (see
[How to use this document](#how-to-use-this-document)).

| Date | PgVault version | Test ID | Result (pass / fail / skipped / idea) | What I saw | Screenshot |
|---|---|---|---|---|---|
| | | | | | |

## Appendix B: If something goes wrong

| Problem | Likely cause | What to do |
|---|---|---|
| The website says `DATABASE_URL still says YOUR_PASSWORD` | `.env` not filled in | S-04 |
| `password authentication failed` in the website's terminal | wrong password in `.env`, or a special character not percent-encoded | Retype it; write `@` as `%40`, `:` as `%3A`, `/` as `%2F` |
| `relation "auth.users" does not exist` | Setup (S-02) wasn't run on `taskboard` | Run S-02, then S-03 |
| `function extensions.crypt does not exist` | the same | the same |
| `permission denied for schema auth` when running `01_schema.sql` | you ran it as a user that doesn't own the database | Sign in to PgVault as the database's owner |
| The website shows no lists for Alice | `02_seed.sql` not run, or run before `01_schema.sql` | Run them in order |
| PgVault has no Redis page | PgVault older than 1.3.0 | P-01 |
| An MCP query returns 0 rows | RLS: `pgvault_mcp` has no policy (MC-07) | Expected; add a policy only if you decide to |

## Appendix C: Coverage map

| PgVault page | Tests |
|---|---|
| Project Overview | OV-01 to OV-04, S-04, RE-02 |
| Table Editor | TE-01 to TE-13 |
| SQL Editor | SQ-01 to SQ-14, KB-01 |
| Database | DB-01 to DB-06, S-02 |
| Authentication | AU-01 to AU-11 |
| Storage | ST-01 to ST-04 |
| Access | AC-01 to AC-06 |
| Advisors | AD-01 to AD-05 |
| Logs | LG-01, LG-02 |
| Redis | RE-01 to RE-05 |
| Projects | PR-01 to PR-09, S-01, RE-01, CL-03 |
| Backups | BK-01 to BK-06 |
| Server | SV-01 to SV-05 |
| Project Settings | PS-01 to PS-06, N-06, NE-01 |
| VS Code MCP | MC-01 to MC-09 |
| API Keys | AK-01 to AK-09 |
| Keyboard Shortcuts, widget, tray | N-02, N-04, N-05, N-07, PS-02 to PS-04, KB-01 to KB-04 |

---

Copyright (c) 2026 10001111. All rights reserved. See [LICENSE](../LICENSE).
