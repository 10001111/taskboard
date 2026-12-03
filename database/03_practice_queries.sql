-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Taskboard example: practice queries, to see with your own eyes how the database keeps lists private.
-- Run them one at a time in any SQL tool (psql, for example), signed in as the database's owner.
-- Each block says who you are pretending to be. Seeing is believing: try the same question as different people.
--
-- How to "become" someone (this is exactly what the website does for every request):
--   Owner:     just run the query. The owner bypasses Row Level Security (RLS).
--   Visitor:   BEGIN; SET LOCAL ROLE anon;  <query>;  ROLLBACK;
--   Alice:     BEGIN;
--              SELECT set_config('request.jwt.claims',
--                     json_build_object('sub', (SELECT id FROM auth.users WHERE email = 'alice@example.com'),
--                                       'role', 'authenticated')::text, true);
--              SET LOCAL ROLE authenticated;
--              <query>;  ROLLBACK;
--   (set_config comes first because it looks Alice up in auth.users, which only the owner may read.
--    ROLLBACK at the end puts everything back: you are the owner again.)

-- A. As the owner. You see everyone's rows, because the owner bypasses RLS.
SELECT u.email, l.name AS list, t.title, t.status, t.done, t.due_at
FROM public.tasks t
JOIN public.lists l ON l.id = t.list_id
JOIN auth.users u ON u.id = t.user_id
ORDER BY u.email, l.name, t.title;

-- B. As Alice. The same kind of question, but now only Alice's rows come back. Nothing in the query asks
--    for "Alice's rows only": the database adds that rule by itself, so no forgotten WHERE can leak data.
SELECT l.name AS list, t.title, t.done FROM public.tasks t JOIN public.lists l ON l.id = t.list_id;

-- C. As a visitor. Visitors who aren't signed in can read announcements...
SELECT title, published_at FROM public.announcements ORDER BY published_at DESC;

-- D. ...but not lists (expect "permission denied for table lists": 01_schema.sql revoked it).
SELECT * FROM public.lists;

-- E. As Alice. Try to put a task into Bob's list. RLS refuses it
--    ("new row violates row-level security policy").
INSERT INTO public.tasks (list_id, title)
SELECT id, 'Sneaky task' FROM public.lists WHERE name = 'Garage band';
-- (Alice can't even SEE Bob's list, so the SELECT finds nothing and 0 rows are inserted. To see the
--  policy itself refuse, as the owner run: SELECT id FROM public.lists WHERE name = 'Garage band';
--  then, as Alice: INSERT INTO public.tasks (list_id, title) VALUES (<that id>, 'Sneaky task');)

-- F. As the owner. How the database finds a list's tasks: put EXPLAIN in front to see its plan. Today
--    you'll see a "Seq Scan" on tasks (it reads them all). After
--    CREATE INDEX tasks_list_id_idx ON public.tasks (list_id); and with enough rows, an "Index Scan" or
--    "Bitmap Index Scan": it goes straight to the right ones, like a book's index.
EXPLAIN SELECT * FROM public.tasks WHERE list_id = 1;

-- G. As the owner. The website's own connections, as the database lists them.
SELECT pid, usename, application_name, state, query_start
FROM pg_stat_activity
WHERE application_name = 'taskboard-example';
