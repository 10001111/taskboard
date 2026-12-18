# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""Where copies of the website run (database/14_copy_sightings.sql).

The page's script knows the author's own addresses (frontend/app.js, reportCopy). Served from any other address, it
posts that address to the official site's /api/ping, at most once a day per browser, and it is recorded here. The
owner reads the list in SQL:

    SELECT * FROM public.copy_sightings ORDER BY last_seen DESC;

The address comes from the browser's Origin header, which a web page can't change. Only the copy's address and page
are kept, nothing about its visitors. Anyone can still send a made-up report with a tool like curl, so a row is a
lead to check, not proof.
"""
import logging
import re

import db
import migrations

MAX_BODY = 1000   # bytes; a report is one address
MAX_PAGE = 300
# scheme://host[:port], as browsers send it: a lower-case DNS name (punycode for other alphabets) or an IP address.
ORIGIN = re.compile(r"https?://([a-z0-9-]+(\.[a-z0-9-]+)*|\[[0-9a-f:.]+\])(:\d{1,5})?")
log = logging.getLogger("taskboard")


def _origin(value) -> str | None:
    """The copy's address, from the Origin header, if it looks like one: "https://copy.example.com"."""
    if not isinstance(value, str) or len(value) > 200:
        return None
    value = value.strip().lower()
    return value if ORIGIN.fullmatch(value) else None


def _page(body: str, origin: str) -> str | None:
    """The reported page's path ("/" or "/board"), if the report names a page at that same address."""
    if not body.lower().startswith(origin + "/"):
        return None
    path = body[len(origin):].split("?", 1)[0].split("#", 1)[0]
    return path[:MAX_PAGE] if path.isprintable() else None


def record(origin_header, body: str) -> bool:
    """Remember one report. False, and nothing saved, unless it came from a web page at a real-looking address."""
    origin = _origin(origin_header)
    if origin is None:
        return False
    migrations.ensure_copy_schema()
    with db.as_role("anon") as conn:
        conn.execute("SELECT public.record_copy_sighting(%s, %s)", [origin, _page(body, origin)])
    log.warning("a copy of the website reported itself at %s", origin)
    return True
