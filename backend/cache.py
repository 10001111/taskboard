# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""Optional Redis: a visit counter and a 60-second cache of the announcements.

Off unless REDIS_URL is set in .env (and the redis package is installed). Without it, every function here
quietly does nothing, so the website works the same, just without the cache.

Why it's here: it shows, in a few lines, what a cache is for (answering repeated questions without asking the
database again). With Redis on, you'll find two keys in it:
  taskboard:visits         a counter (a string), no expiry
  taskboard:announcements:v2  JSON text, with a TTL of 60 seconds
"""
import json

_client = None


def init(redis_url: str | None) -> None:
    global _client
    if not redis_url:
        return
    try:
        import redis
    except ImportError:
        print("REDIS_URL is set but the redis package isn't installed: pip install redis. Running without Redis.")
        return
    _client = redis.Redis.from_url(redis_url, socket_timeout=1, decode_responses=True)
    try:
        _client.ping()
        print("Redis: connected.")
    except redis.RedisError as exc:
        print(f"Redis isn't answering ({type(exc).__name__}). Running without Redis.")
        _client = None


def enabled() -> bool:
    return _client is not None


def count_visit() -> int | None:
    if _client is None:
        return None
    try:
        return int(_client.incr("taskboard:visits"))
    except Exception:  # a cache must never break the page
        return None


def visits() -> int | None:
    if _client is None:
        return None
    try:
        return int(_client.get("taskboard:visits") or 0)
    except Exception:
        return None


def get_json(key: str):
    if _client is None:
        return None
    try:
        text = _client.get(key)
        return json.loads(text) if text else None
    except Exception:
        return None


def set_json(key: str, value, seconds: int) -> None:
    if _client is None:
        return
    try:
        _client.set(key, json.dumps(value, default=str), ex=seconds)
    except Exception:
        pass


def forget(key: str) -> None:
    if _client is not None:
        try:
            _client.delete(key)
        except Exception:
            pass
