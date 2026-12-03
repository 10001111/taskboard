-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Taskboard example: a chat room for each shared practice account (Alice, Bob).
--
-- Run it in any SQL tool (psql, for example), signed in as the database's owner, AFTER 05_profiles.sql.
-- Running it twice changes nothing.
--
-- Many visitors can be signed in as Alice at the same moment, and they can't see each other. A chat turns that
-- crowd into company: everyone signed in to one practice account shares that account's room.
--
-- The room IS the account. Each message belongs to the account's user_id (DEFAULT auth.uid(), so the website never
-- sends an id), and Row Level Security lets an account read and write only its own room. Alice's visitors never see
-- Bob's room, by the same rule that keeps everyone's lists private. The website (backend/chat.py) opens the chat
-- only for the two practice accounts, checks each message, and keeps only the latest 100 per room.

-- 1. The table -------------------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS public.chat_messages (
    id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id    uuid NOT NULL DEFAULT auth.uid() REFERENCES auth.users (id) ON DELETE CASCADE,  -- the room
    nickname   text NOT NULL CHECK (length(nickname) BETWEEN 1 AND 24),  -- who wrote it, as they named themselves
    body       text NOT NULL CHECK (length(body) BETWEEN 1 AND 300),     -- short messages keep a busy room readable
    sender     text NOT NULL CHECK (length(sender) <= 32),  -- a random id for the visitor's browser, never shown
    created_at timestamptz NOT NULL DEFAULT now()
);
-- The website always asks "this room's newest messages", so the index is (room, id).
CREATE INDEX IF NOT EXISTS chat_messages_room_idx ON public.chat_messages (user_id, id);

-- 2. Grants and Row Level Security: an account reads and writes only its own room --------------------

GRANT SELECT, INSERT, DELETE ON public.chat_messages TO authenticated;  -- DELETE: trimming to the latest 100
REVOKE ALL ON public.chat_messages FROM anon;

ALTER TABLE public.chat_messages ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS chat_messages_own_room ON public.chat_messages;
CREATE POLICY chat_messages_own_room ON public.chat_messages
    FOR ALL TO authenticated
    USING (user_id = (select auth.uid()))
    WITH CHECK (user_id = (select auth.uid()));

-- To undo: DROP TABLE IF EXISTS public.chat_messages;
