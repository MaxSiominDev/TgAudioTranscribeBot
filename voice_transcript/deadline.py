import time
from dataclasses import dataclass


@dataclass(frozen=True)
class Deadline:
    expires_at: float

    @classmethod
    def after(cls, seconds: float) -> "Deadline":
        return cls(time.monotonic() + seconds)

    def remaining(self) -> float:
        return max(0.0, self.expires_at - time.monotonic())

    def expired(self) -> bool:
        return self.remaining() <= 0.0


def timeout_for(base: tuple[float, float], deadline: Deadline | None) -> tuple[float, float]:
    if deadline is None:
        return base
    remaining = deadline.remaining()
    if remaining <= 0:
        raise TimeoutError
    connect, read = base
    return (min(connect, remaining), min(read, remaining))
