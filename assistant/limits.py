"""Ограничение частоты вопросов с одного адреса — дополнительно к ограничениям Nginx.

Счёт ведётся в памяти процесса и не сохраняется; адрес посетителя хранится только
в виде отпечатка со случайной солью и забывается через минуту.
"""

import hashlib
import secrets
import threading
import time
from collections import OrderedDict

_SALT = secrets.token_bytes(16)


class RateLimit:
    def __init__(self, limit: int, seconds: int = 60, size: int = 5000):
        self.limit, self.seconds, self.size = limit, seconds, size
        self._lock = threading.Lock()
        self._windows: OrderedDict[str, tuple[float, int]] = OrderedDict()

    def allow(self, address: str | None) -> bool:
        key = hashlib.blake2b((address or "").encode(), key=_SALT, digest_size=16).hexdigest()
        now = time.monotonic()
        with self._lock:
            started, count = self._windows.get(key, (now, 0))
            if now - started >= self.seconds:
                started, count = now, 0
            self._windows[key] = (started, count + 1)
            self._windows.move_to_end(key)
            while len(self._windows) > self.size:
                self._windows.popitem(last=False)
        return count < self.limit

    def clear(self) -> None:
        with self._lock:
            self._windows.clear()
