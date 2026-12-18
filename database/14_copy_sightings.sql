-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Run after 13_chat_reset.sql. Where copies of the website run.
--
-- The page's script knows the author's own addresses (frontend/app.js, reportCopy). Served from any other address,
-- it tells the official site where it is, at most once a day per browser, and backend/copies.py records it here:
-- one row per address, with when it was first and last seen and how many reports came in. Only the copy's address
-- and page are kept, nothing about its visitors.
--
-- The website can only add reports, never read them. To see them, as the owner:
--     SELECT * FROM public.copy_sightings ORDER BY last_seen DESC;
-- Anyone can send a made-up report, so a row is a lead to check, not proof. The list is capped at 1000 addresses
-- so made-up reports can't fill the database; known addresses keep counting.

CREATE TABLE IF NOT EXISTS public.copy_sightings (
    origin text PRIMARY KEY CHECK (length(origin) <= 200),   -- for example https://copy.example.com
    page text CHECK (length(page) <= 300),                    -- the latest page reported there, for example /
    first_seen timestamptz NOT NULL DEFAULT now(),
    last_seen timestamptz NOT NULL DEFAULT now(),
    hits integer NOT NULL DEFAULT 1
);

REVOKE ALL ON public.copy_sightings FROM PUBLIC, anon, authenticated;
ALTER TABLE public.copy_sightings ENABLE ROW LEVEL SECURITY;  -- no policies: only the owner reads it

CREATE OR REPLACE FUNCTION public.record_copy_sighting(seen_origin text, seen_page text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $$
BEGIN
    UPDATE public.copy_sightings
       SET last_seen = now(), hits = hits + 1, page = coalesce(seen_page, page)
     WHERE origin = seen_origin;
    IF NOT FOUND AND (SELECT count(*) FROM public.copy_sightings) < 1000 THEN
        INSERT INTO public.copy_sightings (origin, page) VALUES (seen_origin, seen_page)
        ON CONFLICT (origin) DO UPDATE
            SET last_seen = now(), hits = public.copy_sightings.hits + 1,
                page = coalesce(EXCLUDED.page, public.copy_sightings.page);
    END IF;
END
$$;
REVOKE ALL ON FUNCTION public.record_copy_sighting(text, text) FROM PUBLIC, authenticated;
GRANT EXECUTE ON FUNCTION public.record_copy_sighting(text, text) TO anon;

-- To undo: DROP FUNCTION IF EXISTS public.record_copy_sighting(text, text); DROP TABLE IF EXISTS public.copy_sightings;
