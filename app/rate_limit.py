"""Brute-force protection for POST /auth/login.

After MAX_FAILURES wrong passwords for the same email from the same IP within
WINDOW_SECONDS, further attempts get 429 Too Many Requests until the window
passes. A successful login clears the counter.

The counter lives in memory: enough for a single API instance (Render free tier).
With several instances it would move to Redis with the same interface.
"""
import os
import threading
import time
from collections import defaultdict, deque

MAX_FAILURES = int(os.environ.get("LOGIN_MAX_FAILURES", "5"))
WINDOW_SECONDS = int(os.environ.get("LOGIN_WINDOW_SECONDS", "900"))


class LoginRateLimiter:
    def __init__(self, max_failures: int = MAX_FAILURES, window: int = WINDOW_SECONDS, clock=time.monotonic):
        self.max_failures = max_failures
        self.window = window
        self.clock = clock
        self._failures = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key):
        attempts = self._failures[key]
        limit = self.clock() - self.window
        while attempts and attempts[0] <= limit:
            attempts.popleft()
        return attempts

    def retry_after(self, key) -> int:
        """Seconds until the next attempt is allowed, or 0 when not blocked."""
        with self._lock:
            attempts = self._prune(key)
            if len(attempts) < self.max_failures:
                return 0
            return max(int(attempts[0] + self.window - self.clock()) + 1, 1)

    def record_failure(self, key) -> None:
        with self._lock:
            self._prune(key).append(self.clock())

    def reset(self, key=None) -> None:
        with self._lock:
            if key is None:
                self._failures.clear()
            else:
                self._failures.pop(key, None)


login_limiter = LoginRateLimiter()
