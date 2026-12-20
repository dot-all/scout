from dataclasses import dataclass

from scout.domain.regions import find_region
from scout.domain.text import normalize
from scout.ports.tender_repository import TenderRepository


@dataclass(frozen=True)
class CommuneOption:
    name: str
    region_code: str | None
    tenders: int


@dataclass(frozen=True)
class AgencyOption:
    code: str
    name: str
    tenders: int


class SearchFilters:
    """Options for the autocomplete controls, drawn from what is actually stored."""

    def __init__(self, repository: TenderRepository) -> None:
        self._repository = repository

    def communes(
        self, query: str = "", region_codes: tuple[str, ...] = (), limit: int = 20
    ) -> list[CommuneOption]:
        words = normalize(query).split()
        merged: dict[str, list[tuple[str, str | None, int]]] = {}
        for commune, region, count in self._repository.commune_counts():
            found = find_region(region)
            code = found.code if found else None
            if region_codes and code not in region_codes:
                continue
            if not all(word in normalize(commune) for word in words):
                continue
            merged.setdefault(normalize(commune), []).append((commune, code, count))
        options = []
        for parts in merged.values():
            name, code, _ = max(parts, key=lambda part: part[2])
            options.append(CommuneOption(name, code, sum(part[2] for part in parts)))
        return sorted(options, key=lambda option: (-option.tenders, option.name))[:limit]

    def agencies(self, query: str = "", limit: int = 20) -> list[AgencyOption]:
        words = normalize(query).split()
        options = [
            AgencyOption(code, name, count)
            for code, name, count in self._repository.agency_counts()
            if all(word in normalize(name) for word in words)
        ]
        return sorted(options, key=lambda option: (-option.tenders, option.name))[:limit]
