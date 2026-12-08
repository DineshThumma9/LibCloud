from collections import OrderedDict
from threading import Lock


class RenderCache:
    """Bounded in-process LRU for rendered SVG/PNG bytes.

    The cache key already contains the share id, render version and every
    display parameter, so entries never need manual invalidation: a new scene
    hashes to a new share id and therefore a new key.
    """

    def __init__(self, max_entries: int = 512, max_bytes: int = 64 * 1024 * 1024):
        self.max_entries = max_entries
        self.max_bytes = max_bytes
        self._data: OrderedDict[str, bytes] = OrderedDict()
        self._size = 0
        self._lock = Lock()

    def get(self, key: str) -> bytes | None:
        with self._lock:
            value = self._data.get(key)
            if value is None:
                return None
            self._data.move_to_end(key)
            return value

    def set(self, key: str, value: bytes) -> None:
        with self._lock:
            existing = self._data.pop(key, None)
            if existing is not None:
                self._size -= len(existing)
            self._data[key] = value
            self._size += len(value)
            while (
                len(self._data) > self.max_entries or self._size > self.max_bytes
            ) and self._data:
                _, evicted = self._data.popitem(last=False)
                self._size -= len(evicted)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._size = 0


render_cache = RenderCache()
