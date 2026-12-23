from dataclasses import dataclass


@dataclass(frozen=True)
class Release:
    version: str
    url: str


def version_parts(value: str) -> tuple[int, ...] | None:
    """``v1.2.3`` or ``1.2.3`` as (1, 2, 3); anything else (pre-releases, text) as None."""
    parts = value.removeprefix("v").split(".")
    if not parts or not all(part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts)


def is_newer(candidate: str, current: str) -> bool:
    newer, older = version_parts(candidate), version_parts(current)
    return newer is not None and older is not None and newer > older
