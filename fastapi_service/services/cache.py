import time
from threading import Lock

_store: dict[str, tuple[float, object]] = {}
_lock = Lock()


def get_or_set(key: str, ttl: int, loader):
    """Return the cached value for `key` if fresh, else call loader() and cache it."""
    now = time.time()
    with _lock:
        hit = _store.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1], True
    value = loader()
    with _lock:
        _store[key] = (now, value)
    return value, False


def invalidate(prefix: str):
    """Clear only cache entries whose key starts with `prefix` — never a global clear."""
    with _lock:
        for key in [k for k in _store if k.startswith(prefix)]:
            del _store[key]
