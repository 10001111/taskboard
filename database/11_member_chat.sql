-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Practice accounts retain separate rooms; all other accounts share the members' room.

CREATE OR REPLACE FUNCTION public.chat_current_room() RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
    SELECT CASE WHEN raw_user_meta_data->>'practice' IN ('alice', 'bob')
                THEN raw_user_meta_data->>'practice' ELSE 'members' END
    FROM auth.users WHERE id = auth.uid()
$$;
REVOKE ALL ON FUNCTION public.chat_current_room() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.chat_current_room() TO authenticated;

ALTER TABLE public.chat_messages ADD COLUMN IF NOT EXISTS room_key text;
ALTER TABLE public.chat_presence ADD COLUMN IF NOT EXISTS room_key text;
ALTER TABLE public.chat_identities ADD COLUMN IF NOT EXISTS room_key text;

UPDATE public.chat_messages t SET room_key = CASE WHEN u.raw_user_meta_data->>'practice' IN ('alice', 'bob')
    THEN u.raw_user_meta_data->>'practice' ELSE 'members' END
FROM auth.users u WHERE t.user_id = u.id AND t.room_key IS NULL;
UPDATE public.chat_presence t SET room_key = CASE WHEN u.raw_user_meta_data->>'practice' IN ('alice', 'bob')
    THEN u.raw_user_meta_data->>'practice' ELSE 'members' END
FROM auth.users u WHERE t.user_id = u.id AND t.room_key IS NULL;
UPDATE public.chat_identities t SET room_key = CASE WHEN u.raw_user_meta_data->>'practice' IN ('alice', 'bob')
    THEN u.raw_user_meta_data->>'practice' ELSE 'members' END
FROM auth.users u WHERE t.user_id = u.id AND t.room_key IS NULL;

-- Older messages may predate the identity table; give their senders stable suffixes before sharing the room.
DO $$
DECLARE
    visitor record;
    inserted integer;
BEGIN
    FOR visitor IN
        SELECT DISTINCT old.user_id, old.sender, old.room_key
        FROM (
            SELECT user_id, sender, room_key FROM public.chat_messages
            UNION
            SELECT user_id, sender, room_key FROM public.chat_presence
        ) old
        WHERE NOT EXISTS (SELECT 1 FROM public.chat_identities i
                          WHERE i.user_id = old.user_id AND i.sender = old.sender)
    LOOP
        inserted := 0;
        FOR attempt IN 1..32 LOOP
            INSERT INTO public.chat_identities (user_id, sender, room_key, suffix)
            VALUES (visitor.user_id, visitor.sender, visitor.room_key, left(md5(gen_random_uuid()::text), 6))
            ON CONFLICT DO NOTHING;
            GET DIAGNOSTICS inserted = ROW_COUNT;
            EXIT WHEN inserted = 1;
        END LOOP;
        IF inserted = 0 THEN
            RAISE EXCEPTION 'Could not reserve a unique chat suffix for an existing visitor';
        END IF;
    END LOOP;
END
$$;

ALTER TABLE public.chat_messages ALTER COLUMN room_key SET DEFAULT public.chat_current_room();
ALTER TABLE public.chat_messages ALTER COLUMN room_key SET NOT NULL;
ALTER TABLE public.chat_presence ALTER COLUMN room_key SET DEFAULT public.chat_current_room();
ALTER TABLE public.chat_presence ALTER COLUMN room_key SET NOT NULL;
ALTER TABLE public.chat_identities ALTER COLUMN room_key SET DEFAULT public.chat_current_room();
ALTER TABLE public.chat_identities ALTER COLUMN room_key SET NOT NULL;

CREATE INDEX IF NOT EXISTS chat_messages_room_key_idx ON public.chat_messages (room_key, id);
CREATE INDEX IF NOT EXISTS chat_presence_room_key_idx ON public.chat_presence (room_key, last_seen);
CREATE INDEX IF NOT EXISTS chat_identities_room_key_idx ON public.chat_identities (room_key, sender);

DROP POLICY IF EXISTS chat_messages_own_room ON public.chat_messages;
DROP POLICY IF EXISTS chat_messages_room_read ON public.chat_messages;
DROP POLICY IF EXISTS chat_messages_room_insert ON public.chat_messages;
CREATE POLICY chat_messages_room_read ON public.chat_messages FOR SELECT TO authenticated
    USING (room_key = (select public.chat_current_room()));
CREATE POLICY chat_messages_room_insert ON public.chat_messages FOR INSERT TO authenticated
    WITH CHECK (user_id = (select auth.uid()) AND room_key = (select public.chat_current_room()));

DROP POLICY IF EXISTS chat_presence_own_room ON public.chat_presence;
DROP POLICY IF EXISTS chat_presence_room_read ON public.chat_presence;
DROP POLICY IF EXISTS chat_presence_room_insert ON public.chat_presence;
DROP POLICY IF EXISTS chat_presence_owner_update ON public.chat_presence;
DROP POLICY IF EXISTS chat_presence_room_delete ON public.chat_presence;
CREATE POLICY chat_presence_room_read ON public.chat_presence FOR SELECT TO authenticated
    USING (room_key = (select public.chat_current_room()));
CREATE POLICY chat_presence_room_insert ON public.chat_presence FOR INSERT TO authenticated
    WITH CHECK (user_id = (select auth.uid()) AND room_key = (select public.chat_current_room()));
CREATE POLICY chat_presence_owner_update ON public.chat_presence FOR UPDATE TO authenticated
    USING (user_id = (select auth.uid()) AND room_key = (select public.chat_current_room()))
    WITH CHECK (user_id = (select auth.uid()) AND room_key = (select public.chat_current_room()));
CREATE POLICY chat_presence_room_delete ON public.chat_presence FOR DELETE TO authenticated
    USING (room_key = (select public.chat_current_room())
           AND (user_id = (select auth.uid()) OR last_seen < now() - interval '990 seconds'));

DROP POLICY IF EXISTS chat_identities_own_room ON public.chat_identities;
DROP POLICY IF EXISTS chat_identities_room_read ON public.chat_identities;
DROP POLICY IF EXISTS chat_identities_room_insert ON public.chat_identities;
CREATE POLICY chat_identities_room_read ON public.chat_identities FOR SELECT TO authenticated
    USING (room_key = (select public.chat_current_room()));
CREATE POLICY chat_identities_room_insert ON public.chat_identities FOR INSERT TO authenticated
    WITH CHECK (user_id = (select auth.uid()) AND room_key = (select public.chat_current_room()));

CREATE OR REPLACE FUNCTION public.chat_trim_messages() RETURNS void
LANGUAGE sql SECURITY DEFINER SET search_path = '' AS $$
    DELETE FROM public.chat_messages
    WHERE room_key = public.chat_current_room() AND id IN (
        SELECT id FROM public.chat_messages WHERE room_key = public.chat_current_room()
        ORDER BY id DESC OFFSET 100
    )
$$;
REVOKE ALL ON FUNCTION public.chat_trim_messages() FROM PUBLIC, anon;
GRANT EXECUTE ON FUNCTION public.chat_trim_messages() TO authenticated;
