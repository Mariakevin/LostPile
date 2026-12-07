"""Pure island state machine and damped-spring animator."""

from __future__ import annotations

from collections.abc import Callable

VALID_MODES = ("pill", "peek", "expanded")


class Spring:
    """Critically/smoothly damped scalar spring for UI morph progress."""

    def __init__(
        self,
        initial: float = 0.0,
        stiffness: float = 320.0,
        damping: float = 30.0,
        epsilon: float = 0.002,
    ):
        self.value = float(initial)
        self.target = float(initial)
        self.velocity = 0.0
        self.stiffness = float(stiffness)
        self.damping = float(damping)
        self.epsilon = float(epsilon)

    def reset(self, value: float) -> None:
        self.value = float(value)
        self.target = float(value)
        self.velocity = 0.0

    def set_target(self, target: float) -> None:
        self.target = float(target)

    @property
    def settled(self) -> bool:
        return (
            abs(self.target - self.value) <= self.epsilon
            and abs(self.velocity) <= self.epsilon
        )

    def step(self, dt: float) -> tuple[float, bool]:
        """Advance spring by ``dt`` seconds (clamped to avoid frame spikes)."""
        if self.settled:
            self.value = self.target
            self.velocity = 0.0
            return self.value, True

        clamped_dt = max(0.0, min(0.05, float(dt)))
        if clamped_dt == 0.0:
            return self.value, False

        accel = self.stiffness * (self.target - self.value) - self.damping * self.velocity
        self.velocity += accel * clamped_dt
        self.value += self.velocity * clamped_dt

        if self.settled:
            self.value = self.target
            self.velocity = 0.0
            return self.value, True
        return self.value, False


class IslandState:
    """Observable mode state shared across window and controllers."""

    def __init__(self, initial_mode: str = "pill"):
        self._mode = initial_mode if initial_mode in VALID_MODES else "pill"
        self._listeners: list[Callable[[str], None]] = []

    @property
    def mode(self) -> str:
        return self._mode

    def subscribe(self, callback: Callable[[str], None]) -> Callable[[], None]:
        """Register a mode-change listener and return an unsubscribe handle."""
        self._listeners.append(callback)

        def _unsubscribe() -> None:
            try:
                self._listeners.remove(callback)
            except ValueError:
                pass

        return _unsubscribe

    def set_mode(self, mode: str) -> bool:
        """Transition to ``mode``; notify listeners only when it changes."""
        if mode not in VALID_MODES or mode == self._mode:
            return False
        self._mode = mode
        for cb in list(self._listeners):
            cb(mode)
        return True

    def expand(self) -> bool:
        return self.set_mode("expanded")

    def show_peek(self) -> bool:
        return self.set_mode("peek")

    def collapse(self) -> bool:
        return self.set_mode("pill")

    def toggle(self) -> str:
        nxt = "pill" if self._mode == "expanded" else "expanded"
        self.set_mode(nxt)
        return nxt
