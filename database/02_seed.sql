-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Taskboard example: sample data. Run once, after 01_schema.sql, in any SQL tool, as the owner.
--
-- Two practice users. Their passwords are written here on purpose, because this is throw-away practice
-- data on your own computer. Never put real passwords in a file like this.
--   alice@example.com  /  alice-practice
--   bob@example.com    /  bob-practice
-- The passwords are hashed the same way sign-up does it (bcrypt via pgcrypto), so the website can't tell
-- these two from accounts people make themselves.

INSERT INTO auth.users (email, encrypted_password, raw_user_meta_data) VALUES
    ('alice@example.com', extensions.crypt('alice-practice', extensions.gen_salt('bf')), '{"name": "Alice"}'),
    ('bob@example.com',   extensions.crypt('bob-practice',   extensions.gen_salt('bf')), '{"name": "Bob"}')
ON CONFLICT (email) DO NOTHING;

INSERT INTO public.announcements (title, body) VALUES
    ('Welcome to Taskboard', 'A simple board for your tasks. Look around as {{practice_alice}} or {{practice_bob}} (the sign-in card shows their passwords), then make your own account.'),
    ('Try Row Level Security', 'Sign in as {{practice_alice}}, then as {{practice_bob}}: each sees only their own lists. The database enforces it, not the website.');

-- Lists and tasks. The owner bypasses RLS, so here we name the user_id ourselves.
INSERT INTO public.lists (user_id, name)
SELECT u.id, l.name
FROM auth.users u
JOIN (VALUES ('alice@example.com', 'Homework'),
             ('alice@example.com', 'Groceries'),
             ('bob@example.com',   'Garage band')) AS l(email, name) ON l.email = u.email;

INSERT INTO public.tasks (list_id, user_id, title, done, details)
SELECT l.id, l.user_id, t.title, t.done, t.details::jsonb
FROM public.lists l
JOIN (VALUES ('Homework',    'Read chapter 3',         false, '{"priority": "high"}'),
             ('Homework',    'Finish the maths sheet', true,  '{"priority": "normal"}'),
             ('Groceries',   'Milk',                   false, '{}'),
             ('Groceries',   'Bread',                  false, '{}'),
             ('Garage band', 'Book the practice room', false, '{"priority": "high"}'),
             ('Garage band', 'Learn the new song',     false, '{}')) AS t(list, title, done, details)
  ON t.list = l.name;
