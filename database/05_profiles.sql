-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Taskboard example: profiles (a picture and a name for every account).
--
-- Run it in any SQL tool (psql, for example), signed in as the database's owner, AFTER 01_schema.sql, 02_seed.sql and
-- 04_kanban_upgrade.sql. Running it twice changes nothing.
--
-- Where each part of an account lives:
--   auth.users.email                 the sign-in email. Only the owner may change auth.users, so the website changes
--                                    it through its owner connection, and only after checking the user's password.
--   public.profiles.display_name     the name shown on the website
--   public.profiles.avatar           the profile picture, as bytes (bytea), with avatar_type saying what kind
-- This split is the same as Supabase's: auth.users belongs to the sign-in system, and a "profiles" table in public
-- holds what the user may change themselves, protected by Row Level Security.

-- 1. The table -------------------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS public.profiles (
    -- One row per account. DEFAULT auth.uid(): the website never sends a user id.
    user_id      uuid PRIMARY KEY DEFAULT auth.uid() REFERENCES auth.users (id) ON DELETE CASCADE,
    display_name text NOT NULL DEFAULT '' CHECK (length(display_name) <= 60),
    avatar       bytea,
    avatar_type  text CHECK (avatar_type IN ('image/png', 'image/jpeg', 'image/webp')),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    -- A picture is at most 512 KB, and a picture always says what kind it is.
    CONSTRAINT profiles_avatar_size CHECK (avatar IS NULL OR octet_length(avatar) <= 524288),
    CONSTRAINT profiles_avatar_has_type CHECK ((avatar IS NULL) = (avatar_type IS NULL))
);

-- 2. Grants and Row Level Security: each user sees and changes only their own profile ---------------

GRANT SELECT, INSERT, UPDATE ON public.profiles TO authenticated;
REVOKE ALL ON public.profiles FROM anon;

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS profiles_own ON public.profiles;
CREATE POLICY profiles_own ON public.profiles
    FOR ALL TO authenticated
    USING (user_id = (select auth.uid()))
    WITH CHECK (user_id = (select auth.uid()));

-- 3. A profile for every account that already exists, named from auth.users' metadata ({"name": "Alice"}).
--    Accounts made later get theirs the first time they open the website.

INSERT INTO public.profiles (user_id, display_name)
SELECT id, left(coalesce(raw_user_meta_data->>'name', ''), 60) FROM auth.users
ON CONFLICT (user_id) DO NOTHING;

-- 4. Mark the two practice accounts, so the sign-in page can always show their CURRENT email, even after
--    someone changes it on the website. The mark is a key in the metadata: {"practice": "alice"}.

UPDATE auth.users
SET raw_user_meta_data = raw_user_meta_data || jsonb_build_object('practice', split_part(email, '@', 1))
WHERE email IN ('alice@example.com', 'bob@example.com')
  AND NOT raw_user_meta_data ? 'practice';

-- To undo: DROP TABLE IF EXISTS public.profiles;
--          UPDATE auth.users SET raw_user_meta_data = raw_user_meta_data - 'practice';
