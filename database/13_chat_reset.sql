-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Run after 11_member_chat.sql. Registered accounts may empty the members' room: every message goes, for everyone.
--
-- The practice rooms can't be reset: anyone who reads the sign-in card can be Alice or Bob, so a reset there would
-- hand every stranger a delete-everything button. chat_resets remembers each room's last reset, so pages that are
-- open elsewhere notice it and clear their list, and the site's owner can see which account did it (reset_by is
-- never readable from the website).

CREATE TABLE IF NOT EXISTS public.chat_resets (
    room_key text PRIMARY KEY,
    reset_at timestamptz NOT NULL DEFAULT now(),
    reset_by uuid REFERENCES auth.users (id) ON DELETE SET NULL
);

REVOKE ALL ON public.chat_resets FROM PUBLIC, anon, authenticated;
GRANT SELECT (room_key, reset_at) ON public.chat_resets TO authenticated;  -- not reset_by
ALTER TABLE public.chat_resets ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS chat_resets_room_read ON public.chat_resets;
CREATE POLICY chat_resets_room_read ON public.chat_resets FOR SELECT TO authenticated
    USING (room_key = (select public.chat_current_room()));

CREATE OR REPLACE FUNCTION public.chat_reset_room() RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
DECLARE
    room text := public.chat_current_room();
    removed integer;
BEGIN
    IF room IS DISTINCT FROM 'members' THEN
        RAISE EXCEPTION 'Only registered accounts can reset a chat room, and only the members'' room'
            USING ERRCODE = '42501';
    END IF;
    DELETE FROM public.chat_messages WHERE room_key = room;
    GET DIAGNOSTICS removed = ROW_COUNT;
    INSERT INTO public.chat_resets (room_key, reset_at, reset_by) VALUES (room, now(), auth.uid())
    ON CONFLICT (room_key) DO UPDATE SET reset_at = EXCLUDED.reset_at, reset_by = EXCLUDED.reset_by;
    RETURN removed;
END
$$;
REVOKE ALL ON FUNCTION public.chat_reset_room() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.chat_reset_room() TO authenticated;

-- To undo: DROP FUNCTION IF EXISTS public.chat_reset_room(); DROP TABLE IF EXISTS public.chat_resets;
