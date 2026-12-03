-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Run after 08_chat_presence.sql. Existing presence names are replaced once to resolve any old duplicates.

ALTER TABLE public.chat_presence ADD COLUMN IF NOT EXISTS nickname_key text;

WITH numbered AS (
    SELECT user_id, sender, 'Guest' || lpad(row_number() OVER (ORDER BY user_id, sender)::text, 19, '0') AS name
    FROM public.chat_presence WHERE nickname_key IS NULL
)
UPDATE public.chat_presence AS presence
SET nickname = numbered.name, nickname_key = lower(numbered.name)
FROM numbered
WHERE presence.user_id = numbered.user_id AND presence.sender = numbered.sender;

ALTER TABLE public.chat_presence ALTER COLUMN nickname_key SET NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS chat_presence_nickname_key_idx ON public.chat_presence (nickname_key);

-- Cross-room access is limited to expired-row cleanup, aggregate counts and name availability.
CREATE OR REPLACE FUNCTION public.chat_name_availability(candidate text, current_sender text)
RETURNS TABLE (connected_count bigint, taken boolean)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = ''
AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM auth.users
        WHERE id = auth.uid() AND raw_user_meta_data->>'practice' IN ('alice', 'bob')
    ) THEN
        RAISE EXCEPTION 'Practice account required' USING ERRCODE = '42501';
    END IF;
    DELETE FROM public.chat_presence WHERE last_seen < now() - interval '990 seconds';
    RETURN QUERY
    SELECT count(*) FILTER (WHERE p.last_seen > now() - interval '90 seconds'),
           coalesce(bool_or(p.nickname_key = candidate
               AND NOT (p.user_id = auth.uid() AND p.sender = current_sender)), false)
    FROM public.chat_presence AS p;
END
$$;
REVOKE ALL ON FUNCTION public.chat_name_availability(text, text) FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.chat_name_availability(text, text) TO authenticated;
