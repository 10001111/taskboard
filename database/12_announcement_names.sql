-- Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
-- Convert only the unedited sample announcements; leave custom announcements untouched.

UPDATE public.announcements
SET body = 'A simple board for your tasks. Look around as {{practice_alice}} or {{practice_bob}} (the sign-in card shows their passwords), then make your own account.'
WHERE title = 'Welcome to Taskboard'
  AND body = 'A simple board for your tasks. Look around as Alice or Bob (the sign-in card shows their passwords), then make your own account.';

UPDATE public.announcements
SET body = 'Sign in as {{practice_alice}}, then as {{practice_bob}}: each sees only their own lists. The database enforces it, not the website.'
WHERE title = 'Try Row Level Security'
  AND body = 'Sign in as Alice, then as Bob: each sees only their own lists. The database enforces it, not the website.';
