import random
from dataclasses import dataclass


@dataclass(frozen=True)
class RetryPolicy:
    """When to try a failed call again, and how long to wait first."""

    max_retries: int = 2  # after the first attempt
    base_delay_seconds: float = 1
    max_delay_seconds: float = 8

    def delay_before_retry(
        self, retry_number: int, retry_after: float | None = None
    ) -> float | None:
        """Seconds to wait before retry 1, 2, ... or None to give up.

        `retry_after` is the wait the other side asked for. Too long a wait means give up.
        """
        if retry_number > self.max_retries:
            return None
        if retry_after is not None:
            return retry_after if retry_after <= self.max_delay_seconds else None

        # Doubles each time. The random part stops many callers from retrying at the same moment.
        longest = min(self.base_delay_seconds * 2 ** (retry_number - 1), self.max_delay_seconds)
        return random.uniform(longest / 2, longest)
