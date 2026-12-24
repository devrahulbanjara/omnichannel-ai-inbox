import math
import time
from collections import deque
from collections.abc import Callable


class RateLimiter:
    """Allows `limit` uses per key in any window of `window_seconds`.

    Counts live in this process: each API process has its own, and a restart clears them.
    """

    def __init__(
        self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic
    ) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        self.limit = limit
        self.window_seconds = window_seconds
        self.clock = clock
        self.uses: dict[str, deque[float]] = {}
        self.next_cleanup = -math.inf

    def acquire(self, key: str) -> float:
        """Count one use of `key`. Returns 0 if it is allowed, or the seconds until it will be.
        A refused use is not counted."""
        now = self.clock()
        self._forget_old_keys(now)

        times = self.uses.setdefault(key, deque())
        while times and times[0] <= now - self.window_seconds:
            times.popleft()
        if len(times) >= self.limit:
            return times[0] + self.window_seconds - now
        times.append(now)
        return 0

    def _forget_old_keys(self, now: float) -> None:
        """Once per window, drop keys that were not used in it, so memory does not grow forever."""
        if now < self.next_cleanup:
            return
        self.next_cleanup = now + self.window_seconds
        for key, times in list(self.uses.items()):
            if not times or times[-1] <= now - self.window_seconds:
                del self.uses[key]
