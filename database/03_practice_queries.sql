-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Taskboard example: practice queries for PgVault's SQL Editor.
-- Run them one at a time (select a query, then press Run, which runs only the selection).
-- Change "Run as" under the editor between runs to see Row Level Security at work.

-- A. Run as: Owner (no RLS). You see everyone's rows, because the owner bypasses RLS.
SELECT u.email, l.name AS list, t.title, t.status, t.done, t.due_at
FROM public.tasks t
JOIN public.lists l ON l.id = t.list_id
JOIN auth.users u ON u.id = t.user_id
ORDER BY u.email, l.name, t.title;

-- B. Run as: authenticated user, then pick alice@example.com as the user.
--    The same kind of question, but now only Alice's rows come back. This is exactly what the website
--    does when Alice is signed in: SET LOCAL ROLE authenticated + request.jwt.claims {"sub": <her id>}.
SELECT l.name AS list, t.title, t.done FROM public.tasks t JOIN public.lists l ON l.id = t.list_id;

-- C. Run as: anon. Visitors who aren't signed in can read announcements...
SELECT title, published_at FROM public.announcements ORDER BY published_at DESC;

-- D. ...but not lists (expect "permission denied for table lists": 01_schema.sql revoked it).
SELECT * FROM public.lists;

-- E. Run as: authenticated user (Alice). Try to put a task into Bob's list. RLS refuses it
--    ("new row violates row-level security policy").
INSERT INTO public.tasks (list_id, title)
SELECT id, 'Sneaky task' FROM public.lists WHERE name = 'Garage band';
-- (Alice can't even SEE Bob's list, so the SELECT finds nothing and 0 rows are inserted. To see the
--  policy itself refuse, run as Owner: SELECT id FROM public.lists WHERE name = 'Garage band';
--  then, as Alice: INSERT INTO public.tasks (list_id, title) VALUES (<that id>, 'Sneaky task');)

-- F. Run as: Owner. How the planner finds a list's tasks. Before the Advisors fix you'll see a
--    "Seq Scan" on tasks; after CREATE INDEX tasks_list_id_idx ... (see the testing guide), with enough
--    rows, an "Index Scan" or "Bitmap Index Scan". Use the Explain button instead of Run.
SELECT * FROM public.tasks WHERE list_id = 1;

-- G. Run as: Owner. The website's connections, as PgVault's Logs -> Connections tab shows them.
SELECT pid, usename, application_name, state, query_start
FROM pg_stat_activity
WHERE application_name = 'taskboard-example';
