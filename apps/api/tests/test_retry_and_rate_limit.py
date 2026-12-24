from app.core.rate_limit import RateLimiter
from app.core.retry import RetryPolicy


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def acquire(limiter: RateLimiter, key: str) -> float:
    return limiter.acquire(key)


def test_delay_doubles_and_stops_at_the_maximum():
    policy = RetryPolicy(max_retries=5, base_delay_seconds=1, max_delay_seconds=3)

    for _ in range(50):  # the delay has a random part
        assert 0.5 <= policy.delay_before_retry(1) <= 1
        assert 1 <= policy.delay_before_retry(2) <= 2
        assert 1.5 <= policy.delay_before_retry(5) <= 3


def test_no_delay_after_the_last_retry():
    assert RetryPolicy(max_retries=2).delay_before_retry(3) is None


def test_short_requested_wait_is_followed_and_a_long_one_gives_up():
    policy = RetryPolicy(max_delay_seconds=8)

    assert policy.delay_before_retry(1, retry_after=5) == 5
    assert policy.delay_before_retry(1, retry_after=600) is None


def test_use_is_allowed_again_when_the_oldest_one_leaves_the_window():
    clock = FakeClock()
    limiter = RateLimiter(2, window_seconds=60, clock=clock)
    assert acquire(limiter, "a") == 0
    clock.now += 10
    assert acquire(limiter, "a") == 0

    assert acquire(limiter, "a") == 50

    clock.now += 50
    assert acquire(limiter, "a") == 0


def test_keys_have_separate_limits():
    limiter = RateLimiter(1, window_seconds=60, clock=FakeClock())

    assert acquire(limiter, "a") == 0
    assert acquire(limiter, "b") == 0
    assert acquire(limiter, "a") > 0


def test_unused_keys_are_forgotten():
    clock = FakeClock()
    limiter = RateLimiter(1, window_seconds=60, clock=clock)
    acquire(limiter, "old")
    clock.now += 61

    acquire(limiter, "new")

    assert list(limiter.uses) == ["new"]
