import asyncio
import time


class TokenBucket:
    """Async token bucket.

    ``capacity`` is the maximum burst size.
    ``fill_rate`` is the number of tokens added per second.
    """

    def __init__(self, capacity: int, fill_rate: float):
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        if fill_rate <= 0:
            raise ValueError("fill_rate must be > 0")

        self.capacity = float(capacity)
        self.fill_rate = float(fill_rate)
        self.tokens = float(capacity)
        self.last_checked = time.monotonic()
        self.blocked_until = 0.0

    async def acquire(self, tokens: float = 1.0) -> None:
        """Wait until ``tokens`` are available, then consume them."""
        if tokens <= 0:
            raise ValueError("tokens must be > 0")
        if tokens > self.capacity:
            raise ValueError("tokens cannot exceed bucket capacity")

        while True:
            now = time.monotonic()
            elapsed = max(0.0, now - self.last_checked)
            self.tokens = min(
                self.capacity,
                self.tokens + elapsed * self.fill_rate,
            )
            self.last_checked = now

            blocked_for = self.blocked_until - now
            if blocked_for > 0:
                await asyncio.sleep(blocked_for)
                continue

            if self.tokens >= tokens:
                self.tokens -= tokens
                return

            await asyncio.sleep((tokens - self.tokens) / self.fill_rate)

    def block(self, seconds: float) -> None:
        """Pause this bucket's host for ``seconds`` (e.g. after a 429)."""
        if seconds <= 0:
            return
        self.blocked_until = max(
            self.blocked_until,
            time.monotonic() + float(seconds),
        )
