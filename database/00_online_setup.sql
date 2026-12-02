-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Taskboard example: setup for an ONLINE database (Neon, or any host that gives no superuser).
--
-- On your own computer, PgVault's Setup does this step. Cloud hosts such as Neon don't give a superuser, and
-- PgVault's Setup needs one, so this file creates just what Taskboard needs, as the database's owner:
--   - the roles anon and authenticated (the same names PgVault and Supabase use), which the owner may SET ROLE to
--   - pgcrypto in the schema "extensions", for bcrypt passwords (extensions.crypt, extensions.gen_salt)
--   - auth.users and auth.uid(), the same shape as PgVault's
-- Run it first, as the owner (on Neon: neondb_owner), then 01_schema.sql, 02_seed.sql, 04, 05 and 06.
-- Running it twice changes nothing. It needs PostgreSQL 16 or later (for WITH INHERIT FALSE, SET TRUE).

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'anon') THEN
        CREATE ROLE anon NOLOGIN NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'authenticated') THEN
        CREATE ROLE authenticated NOLOGIN NOINHERIT;
    END IF;
    -- The owner may switch to these roles (the website does SET LOCAL ROLE), without inheriting their rights.
    -- Skipped when it already may (a rerun, or roles that PgVault's Setup made on this server earlier).
    IF NOT (pg_has_role(current_user, 'anon', 'SET') AND pg_has_role(current_user, 'authenticated', 'SET')) THEN
        EXECUTE format('GRANT anon, authenticated TO %I WITH INHERIT FALSE, SET TRUE', current_user);
    END IF;
END
$$;

CREATE SCHEMA IF NOT EXISTS extensions;
GRANT USAGE ON SCHEMA extensions TO anon, authenticated;
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;

CREATE SCHEMA IF NOT EXISTS auth;
CREATE TABLE IF NOT EXISTS auth.users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    email text UNIQUE,
    encrypted_password text,
    role text NOT NULL DEFAULT 'authenticated',
    raw_user_meta_data jsonb NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    last_sign_in_at timestamptz,
    banned_until timestamptz
);
ALTER TABLE auth.users ENABLE ROW LEVEL SECURITY;  -- no policies: anon and authenticated never read it

CREATE OR REPLACE FUNCTION auth.jwt() RETURNS jsonb
LANGUAGE sql STABLE SET search_path = '' AS $$
    SELECT coalesce(nullif(current_setting('request.jwt.claims', true), '')::jsonb, '{}'::jsonb)
$$;

CREATE OR REPLACE FUNCTION auth.uid() RETURNS uuid
LANGUAGE sql STABLE SET search_path = '' AS $$
    SELECT nullif(nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub', '')::uuid
$$;

GRANT USAGE ON SCHEMA auth TO anon, authenticated;
GRANT EXECUTE ON FUNCTION auth.jwt(), auth.uid() TO anon, authenticated;
REVOKE ALL ON auth.users FROM anon, authenticated;
GRANT USAGE ON SCHEMA public TO anon, authenticated;
