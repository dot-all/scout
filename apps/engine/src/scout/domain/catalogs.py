import csv
from dataclasses import dataclass
from functools import cache
from importlib import resources

from scout.domain.text import normalize


@dataclass(frozen=True)
class Segment:
    code: str
    name: str


@dataclass(frozen=True)
class Rubro:
    code: str
    segment: str
    family: str
    name: str


@dataclass(frozen=True)
class Agency:
    code: str
    name: str
    sector: str


def _rows(filename: str) -> list[dict[str, str]]:
    source = resources.files("scout.domain.reference").joinpath(filename)
    return list(csv.DictReader(source.read_text(encoding="utf-8").splitlines()))


@cache
def segments() -> tuple[Segment, ...]:
    return tuple(Segment(row["code"], row["name"]) for row in _rows("segments.csv"))


@cache
def rubros() -> tuple[Rubro, ...]:
    return tuple(
        Rubro(row["code"], row["segment"], row["family"], row["name"])
        for row in _rows("rubros.csv")
    )


@cache
def agencies() -> tuple[Agency, ...]:
    return tuple(Agency(row["code"], row["name"], row["sector"]) for row in _rows("agencies.csv"))


def segment_name(code: str) -> str | None:
    return next((segment.name for segment in segments() if segment.code == code), None)


def search_agencies(query: str, limit: int = 10) -> list[Agency]:
    words = normalize(query).split()
    if not words:
        return []
    found = [
        agency for agency in agencies() if all(word in normalize(agency.name) for word in words)
    ]
    return found[:limit]
