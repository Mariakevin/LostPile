"""Priority-ordered temporary peek queue for system OSDs and notifications."""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class PeekEvent:
    """Transient top-edge alert or OSD shown in ``peek`` mode."""

    key: str
    icon: str
    title: str
    body: str = ""
    progress: float | None = None
    priority: int = 50
    duration: float = 2.4
    seq: int = 0


class PeekQueue:
    """Bounded priority queue deduplicating consecutive updates by ``key``."""

    def __init__(self, max_size: int = 12):
        self._max_size = max(1, int(max_size))
        self._seq = 0
        self._items: list[PeekEvent] = []

    def __len__(self) -> int:
        return len(self._items)

    def clear(self) -> None:
        self._items.clear()

    def push(self, event: PeekEvent) -> PeekEvent:
        """Insert or replace matching-key event, maintaining priority + FIFO order."""
        self._seq += 1
        stamped = replace(event, seq=self._seq)
        if stamped.key:
            self._items = [it for it in self._items if it.key != stamped.key]
        self._items.append(stamped)
        self._items.sort(key=lambda it: (-it.priority, it.seq))
        if len(self._items) > self._max_size:
            self._items = self._items[: self._max_size]
        return stamped

    def pop_next(self) -> PeekEvent | None:
        """Pop the highest-priority pending peek, or None if empty."""
        if not self._items:
            return None
        return self._items.pop(0)
