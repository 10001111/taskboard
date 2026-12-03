-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Run after 07_chat.sql. Presence belongs to a practice account's room, not to the shared account itself.

CREATE TABLE IF NOT EXISTS public.chat_presence (
    user_id uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users (id) ON DELETE CASCADE,
    sender text NOT NULL CHECK (length(sender) BETWEEN 1 AND 32),
    nickname text NOT NULL CHECK (length(nickname) BETWEEN 1 AND 24),
    last_seen timestamptz NOT NULL DEFAULT now(),
    last_active timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, sender)
);

GRANT SELECT, INSERT, UPDATE, DELETE ON public.chat_presence TO authenticated;
REVOKE ALL ON public.chat_presence FROM anon;
ALTER TABLE public.chat_presence ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS chat_presence_own_room ON public.chat_presence;
CREATE POLICY chat_presence_own_room ON public.chat_presence
    FOR ALL TO authenticated
    USING (user_id = (select auth.uid()))
    WITH CHECK (user_id = (select auth.uid()));
