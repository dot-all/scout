from collections.abc import Sequence
from datetime import datetime
from typing import Literal

from scout.domain.matching import Match

Order = Literal["relevance", "closing", "amount"]


def sort_matches(matches: Sequence[Match], order: Order) -> list[Match]:
    """Reorder matches; unknown dates and amounts always go last."""
    if order == "closing":
        return sorted(
            matches,
            key=lambda m: (m.tender.closes_at is None, m.tender.closes_at or datetime.max),
        )
    if order == "amount":
        return sorted(
            matches,
            key=lambda m: (m.tender.estimated_amount is None, -(m.tender.estimated_amount or 0)),
        )
    return list(matches)
