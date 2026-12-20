from collections.abc import Collection, Sequence
from dataclasses import dataclass

from scout.domain.award import Award

MIN_TERRITORY_WINS = 2


@dataclass(frozen=True)
class Winner:
    supplier_code: str
    supplier_name: str
    amount: float
    currency: str
    followed: bool


@dataclass(frozen=True)
class TerritoryHint:
    supplier_code: str
    supplier_name: str
    wins: int


def winners_of(awards: Sequence[Award], followed_codes: Collection[str]) -> list[Winner]:
    """Who won a tender, followed competitors first and then the biggest amounts."""
    winners = [
        Winner(
            a.supplier_code,
            a.supplier_name,
            a.amount,
            a.currency,
            a.supplier_code in followed_codes,
        )
        for a in awards
    ]
    return sorted(winners, key=lambda w: (not w.followed, -w.amount, w.supplier_code))


def territory_hints(
    awards: Sequence[Award],
    followed_codes: Collection[str],
    agency_code: str,
    skip_tender: str,
    minimum: int = MIN_TERRITORY_WINS,
) -> list[TerritoryHint]:
    """Followed suppliers with at least `minimum` past tenders won at the agency."""
    tenders: dict[str, set[str]] = {}
    names: dict[str, str] = {}
    for award in awards:
        if (
            award.agency_code != agency_code
            or award.tender_code == skip_tender
            or award.supplier_code not in followed_codes
        ):
            continue
        tenders.setdefault(award.supplier_code, set()).add(award.tender_code)
        names[award.supplier_code] = award.supplier_name
    hints = [
        TerritoryHint(code, names[code], len(won))
        for code, won in tenders.items()
        if len(won) >= minimum
    ]
    return sorted(hints, key=lambda h: (-h.wins, h.supplier_code))
