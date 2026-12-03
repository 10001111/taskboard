-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Taskboard example: the database schema.
--
-- Run it in any SQL tool (psql, for example), signed in as the database's owner, AFTER 00_setup.sql, which creates what this
-- file relies on:
--   * the roles anon and authenticated
--   * auth.users (the sign-in table) and auth.uid() (the id of the signed-in user)
--   * the pgcrypto extension in the "extensions" schema (used to hash passwords)
--
-- Run it once. To start again, drop the tables first (see the bottom of this file).

-- 1. Announcements: anyone may read them, even visitors who aren't signed in -------------------

CREATE TABLE public.announcements (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title        text NOT NULL,
    body         text NOT NULL,
    published_at timestamptz NOT NULL DEFAULT now()
);

-- 2. Lists: each signed-in user has their own lists (for example "Homework") -------------------

CREATE TABLE public.lists (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- DEFAULT auth.uid(): the backend never sends a user id; the database fills in who is signed in.
    user_id    uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users (id) ON DELETE CASCADE,
    name       text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX lists_user_id_idx ON public.lists (user_id);

-- 3. Tasks: the items in a list ----------------------------------------------------------------

CREATE TABLE public.tasks (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    list_id    bigint NOT NULL REFERENCES public.lists (id) ON DELETE CASCADE,
    user_id    uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users (id) ON DELETE CASCADE,
    title      text NOT NULL CHECK (length(title) BETWEEN 1 AND 200),
    done       boolean NOT NULL DEFAULT false,
    details    jsonb NOT NULL DEFAULT '{}',  -- free-form extras, for example {"priority": "high"}
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX tasks_user_id_idx ON public.tasks (user_id);
-- There is no index on tasks.list_id yet. With a few hundred tasks nobody notices; with many thousands,
-- finding one list's tasks means reading them all. When that day comes, one line fixes it:
--   CREATE INDEX tasks_list_id_idx ON public.tasks (list_id);

-- 4. Who may touch which table (grants) --------------------------------------------------------
-- Grants say which TABLES a role may use. Row Level Security (below) says which ROWS.

GRANT SELECT ON public.announcements TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.lists, public.tasks TO authenticated;
-- Some setups (Supabase's among them) give anon rights on every new table by default. Visitors who aren't
-- signed in have no business with lists or tasks, so take those away: give only what is needed.
REVOKE ALL ON public.lists, public.tasks FROM anon;

-- 5. Row Level Security (RLS): which rows each role sees ---------------------------------------
-- The table owner (you, in a SQL tool) bypasses RLS. The website runs its queries as
-- "anon" or "authenticated", so these policies decide what the website can see and change.
-- (select auth.uid()) is wrapped in a sub-select so PostgreSQL works it out once per query, not once
-- per row: the unwrapped form asks the same question again for every row it looks at.

ALTER TABLE public.announcements ENABLE ROW LEVEL SECURITY;
CREATE POLICY announcements_read ON public.announcements
    FOR SELECT TO anon, authenticated
    USING (true);

ALTER TABLE public.lists ENABLE ROW LEVEL SECURITY;
CREATE POLICY lists_own ON public.lists
    FOR ALL TO authenticated
    USING (user_id = (select auth.uid()))
    WITH CHECK (user_id = (select auth.uid()));

ALTER TABLE public.tasks ENABLE ROW LEVEL SECURITY;
CREATE POLICY tasks_own ON public.tasks
    FOR ALL TO authenticated
    USING (user_id = (select auth.uid()))
    WITH CHECK (
        user_id = (select auth.uid())
        -- and the list must be yours too, so nobody can put a task into someone else's list
        AND EXISTS (SELECT 1 FROM public.lists l WHERE l.id = list_id AND l.user_id = (select auth.uid()))
    );

-- To start again (this deletes the example's data):
--   DROP TABLE IF EXISTS public.tasks, public.lists, public.announcements;
