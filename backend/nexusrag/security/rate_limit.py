from collections import OrderedDict
from math import ceil
from threading import Lock
from time import monotonic


class LoginLimiter:
    """Fixed-window local throttle with bounded storage and synchronized updates."""

    def __init__(self, window_seconds: int = 60, capacity: int = 8192):
        self.window = window_seconds
        self.capacity = capacity
        self._entries: OrderedDict[tuple[str, str], tuple[int, float]] = OrderedDict()
        self._lock = Lock()

    def retry_after(self, peer: str, email: str) -> int:
        limits = ((("ip", peer), 20), (("account", email), 5))
        now = monotonic()
        with self._lock:
            while self._entries and next(iter(self._entries.values()))[1] <= now:
                self._entries.popitem(last=False)
            if len(self._entries) > self.capacity - len(limits):
                return ceil(next(iter(self._entries.values()))[1] - now)
            delays = [
                ceil(self._entries[key][1] - now)
                for key, maximum in limits if key in self._entries and self._entries[key][0] >= maximum
            ]
            if delays:
                return max(delays)
            for key, _ in limits:
                count, deadline = self._entries.get(key, (0, now + self.window))
                self._entries[key] = (count + 1, deadline)
        return 0
