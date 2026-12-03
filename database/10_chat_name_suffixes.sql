-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Run after 08_chat_presence.sql. The old nickname key was derived from the nickname and is no longer needed.

DROP FUNCTION IF EXISTS public.chat_name_availability(text, text);
ALTER TABLE public.chat_presence DROP COLUMN IF EXISTS nickname_key;

CREATE TABLE IF NOT EXISTS public.chat_identities (
    user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users (id) ON DELETE CASCADE,
    sender text NOT NULL CHECK (length(sender) BETWEEN 1 AND 32),
    suffix text NOT NULL CHECK (suffix ~ '^[a-z0-9]{6}$'),
    PRIMARY KEY (user_id, sender)
);

-- A unique four-character prefix also makes every six-character suffix unique across both rooms.
CREATE UNIQUE INDEX IF NOT EXISTS chat_identities_prefix_idx ON public.chat_identities (left(suffix, 4));
GRANT SELECT, INSERT ON public.chat_identities TO authenticated;
REVOKE ALL ON public.chat_identities FROM anon;
ALTER TABLE public.chat_identities ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS chat_identities_own_room ON public.chat_identities;
CREATE POLICY chat_identities_own_room ON public.chat_identities
    FOR ALL TO authenticated
    USING (user_id = (select auth.uid()))
    WITH CHECK (user_id = (select auth.uid()));
