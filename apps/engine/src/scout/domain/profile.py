from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    keywords: tuple[str, ...] = ()
    regions: tuple[str, ...] = ()
    segments: tuple[int, ...] = ()
    min_amount: float | None = None
