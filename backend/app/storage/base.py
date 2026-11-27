import logging
import time
from typing import Any

from motor.motor_asyncio import AsyncIOMotorDatabase

log = logging.getLogger(__name__)


class BaseStore:
    """Shared MongoDB cooldown recovery and bounded LRU helpers for stores."""

    DB_RETRY_COOLDOWN_SECONDS = 30.0

    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self._db_warned = False
        self._db_retry_at = 0.0

    @property
    def _db_available(self) -> bool:
        return time.monotonic() >= self._db_retry_at

    @_db_available.setter
    def _db_available(self, available: bool) -> None:
        self._db_retry_at = 0.0 if available else time.monotonic() + self.DB_RETRY_COOLDOWN_SECONDS

    def _warn_db(self, err: Exception):
        self._db_retry_at = time.monotonic() + self.DB_RETRY_COOLDOWN_SECONDS
        if not self._db_warned:
            log.warning(
                "MongoDB unavailable (%s) — falling back to in-memory caching for %.0fs",
                err,
                self.DB_RETRY_COOLDOWN_SECONDS,
            )
            self._db_warned = True

    def _mark_db_ok(self) -> None:
        self._db_retry_at = 0.0
        self._db_warned = False

    @staticmethod
    def _lru_set(cache: dict[str, Any], key: str, value: Any, max_size: int) -> Any:
        """Insert or touch a key in a bounded insertion-ordered LRU dict."""
        cache.pop(key, None)
        cache[key] = value
        while len(cache) > max_size:
            cache.pop(next(iter(cache)), None)
        return value
