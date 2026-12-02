-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Taskboard example: drawn pictures (presets) for profiles.
--
-- Run this in PgVault's SQL Editor as the database's owner, AFTER 05_profiles.sql. Running it twice changes nothing.
--
-- Alice and Bob are shared practice accounts: anyone who reads the sign-in page can use them. So their picture can
-- only be one of the website's own drawings (frontend/avatars/<name>.svg), never an uploaded photo: nobody can
-- give them an offensive picture or a real person's face. Accounts people make themselves may still upload a
-- photo, which only they can see (Row Level Security on public.profiles).

ALTER TABLE public.profiles ADD COLUMN IF NOT EXISTS avatar_preset text;

ALTER TABLE public.profiles DROP CONSTRAINT IF EXISTS profiles_avatar_preset_check;
ALTER TABLE public.profiles ADD CONSTRAINT profiles_avatar_preset_check
    CHECK (avatar_preset IN ('fox', 'owl', 'cat', 'whale', 'robot', 'cactus', 'planet', 'rocket'));

-- A profile shows a drawing OR an uploaded picture, never both.
ALTER TABLE public.profiles DROP CONSTRAINT IF EXISTS profiles_one_picture;
UPDATE public.profiles SET avatar_preset = NULL WHERE avatar IS NOT NULL AND avatar_preset IS NOT NULL;
ALTER TABLE public.profiles ADD CONSTRAINT profiles_one_picture CHECK (avatar IS NULL OR avatar_preset IS NULL);

-- To undo: ALTER TABLE public.profiles DROP COLUMN IF EXISTS avatar_preset;
