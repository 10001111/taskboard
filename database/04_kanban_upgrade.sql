-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Taskboard example: the Kanban upgrade.
--
-- Run it in any SQL tool (psql, for example), signed in as the database's owner, AFTER 01_schema.sql and 02_seed.sql.
-- It works on a new database and on one you have used for a while, and running it twice changes nothing.
--
-- What it adds to public.tasks, for the Kanban board (To do / In progress / Done):
--   status       which column the card is in: 'todo', 'doing' or 'done'
--   position     its place in that column (1 = top)
--   description  a longer note, shown when you open a card
--   due_at       when it's due; the website counts down to it
-- Priority stays where it was, inside the details JSON: {"priority": "high"}.
--
-- The old "done" column stays too, and a trigger keeps it in step with status:
--   set status to 'done'  -> done becomes true
--   set done to true      -> status becomes 'done' (and false moves the card back to 'todo')
-- So setting done = true by hand (in a SQL tool, say) still moves the card to the Done column.

-- 1. The new columns ------------------------------------------------------------------------------
-- A real project calls a file like this a "migration": a change to a table that already holds data.
-- ADD COLUMN ... DEFAULT fills every existing row at once, so nothing is left empty.

ALTER TABLE public.tasks
    ADD COLUMN IF NOT EXISTS status      text        NOT NULL DEFAULT 'todo',
    ADD COLUMN IF NOT EXISTS position    integer     NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS description text        NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS due_at      timestamptz;

-- CHECK constraints: the database refuses a status that isn't one of the three columns, and an essay of a
-- description. (Dropped first, so running this file twice doesn't fail.)
ALTER TABLE public.tasks DROP CONSTRAINT IF EXISTS tasks_status_check;
ALTER TABLE public.tasks ADD CONSTRAINT tasks_status_check CHECK (status IN ('todo', 'doing', 'done'));
ALTER TABLE public.tasks DROP CONSTRAINT IF EXISTS tasks_description_check;
ALTER TABLE public.tasks ADD CONSTRAINT tasks_description_check CHECK (length(description) <= 2000);

-- Tasks that were already ticked belong in the Done column.
UPDATE public.tasks SET status = 'done' WHERE done AND status <> 'done';

-- 2. The trigger that keeps done and status in step -----------------------------------------------
-- A trigger is a function the database runs by itself, here just before a row is saved. It runs as
-- whoever made the change, so Row Level Security still applies. SET search_path = '' is a safety habit
-- (database checkers warn about functions without it): the function can't be tricked into using a
-- look-alike table from another schema.

CREATE OR REPLACE FUNCTION public.tasks_sync_done()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = ''
AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.done OR NEW.status = 'done' THEN
            NEW.status := 'done';
            NEW.done := true;
        END IF;
    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        NEW.done := (NEW.status = 'done');            -- the card moved: status wins
    ELSIF NEW.done IS DISTINCT FROM OLD.done THEN
        NEW.status := CASE WHEN NEW.done THEN 'done' ELSE 'todo' END;  -- someone ticked "done"
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS tasks_sync_done ON public.tasks;
CREATE TRIGGER tasks_sync_done
    BEFORE INSERT OR UPDATE ON public.tasks
    FOR EACH ROW EXECUTE FUNCTION public.tasks_sync_done();

-- 3. Sample details for the practice tasks --------------------------------------------------------
-- Only tasks whose description is still empty are filled in, so your own changes are kept.
-- Due dates are counted from now, so the countdowns always have something to show.

UPDATE public.tasks t
SET description = v.description,
    due_at      = now() + v.due_in::interval,
    status      = CASE WHEN t.done THEN 'done' ELSE v.status END
FROM (VALUES
    ('Read chapter 3',         'Pages 41 to 68. Write down the five key dates for the quiz on Friday.', '2 days 5 hours', 'todo'),
    ('Finish the maths sheet', 'Fractions worksheet, questions 1 to 20.',                                NULL,             'done'),
    ('Milk',                   'Two litres, semi-skimmed.',                                              '20 hours',       'todo'),
    ('Bread',                  'A wholemeal loaf.',                                                      NULL,             'todo'),
    ('Book the practice room', 'Saturday afternoon, two hours. Ask whether the drum kit is free.',       '3 hours',        'doing'),
    ('Learn the new song',     'The chords are in the shared folder. Practise the bridge.',              '6 days',         'todo')
) AS v(title, description, due_in, status)
WHERE t.title = v.title AND t.description = '';

-- A few more tasks for Alice's Homework list, so each column has cards. Skipped if they are already there.
INSERT INTO public.tasks (list_id, user_id, title, description, status, due_at, details)
SELECT l.id, l.user_id, v.title, v.description, v.status, now() + v.due_in::interval, v.details::jsonb
FROM public.lists l
JOIN auth.users u ON u.id = l.user_id AND u.email = 'alice@example.com'
CROSS JOIN (VALUES
    ('Revise for the science quiz', 'Go over the notes on cells and organs, then do the practice questions at the end of unit 4.', 'doing', '3 hours 12 minutes', '{"priority": "high"}'),
    ('Write the history essay',     '800 words on the printing press. Draft it first, then check the sources.',                    'todo',  '5 days',             '{"priority": "normal"}'),
    ('Return the library book',     'It was due back yesterday. Drop it at the front desk.',                                       'todo',  '-1 day -2 hours',    '{"priority": "low"}')
) AS v(title, description, status, due_in, details)
WHERE l.name = 'Homework'
  AND NOT EXISTS (SELECT 1 FROM public.tasks t WHERE t.list_id = l.id AND t.title = v.title);

-- Give every card a place in its column (1, 2, 3 ... from the oldest), where it doesn't have one yet.
UPDATE public.tasks t
SET position = r.n
FROM (SELECT id, row_number() OVER (PARTITION BY list_id, status ORDER BY created_at, id) AS n
      FROM public.tasks) r
WHERE r.id = t.id AND t.position = 0;

-- To undo this upgrade (the board then stops working until you run this file again):
--   DROP TRIGGER IF EXISTS tasks_sync_done ON public.tasks;
--   DROP FUNCTION IF EXISTS public.tasks_sync_done();
--   ALTER TABLE public.tasks DROP COLUMN status, DROP COLUMN position, DROP COLUMN description, DROP COLUMN due_at;
