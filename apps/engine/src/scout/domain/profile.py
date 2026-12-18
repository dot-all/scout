from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    keywords: tuple[str, ...] = ()
    regions: tuple[str, ...] = ()
    segments: tuple[int, ...] = ()
    min_amount: float | None = None
    region_codes: tuple[str, ...] = ()
    communes: tuple[str, ...] = ()
    agency_codes: tuple[str, ...] = ()
    rubro_codes: tuple[str, ...] = ()
