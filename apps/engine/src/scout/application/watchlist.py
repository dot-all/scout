from collections.abc import Sequence
from datetime import datetime

from scout.domain.tender_detail import TenderDetail
from scout.domain.watchlist import MAX_WATCHED_SUPPLIERS, WatchedAward, WatchedSupplier
from scout.ports.award_repository import AwardRepository
from scout.ports.tender_repository import TenderRepository
from scout.ports.watchlist_repository import WatchlistRepository


class SupplierNotFoundError(Exception):
    """The supplier has no stored awards."""


class WatchlistFullError(Exception):
    """The watchlist already reached its maximum size."""


class ManageWatchlist:
    def __init__(
        self,
        watchlist: WatchlistRepository,
        awards: AwardRepository,
        tenders: TenderRepository,
    ) -> None:
        self._watchlist = watchlist
        self._awards = awards
        self._tenders = tenders

    def all(self) -> Sequence[WatchedSupplier]:
        return self._watchlist.all()

    def add(self, supplier_code: str, at: datetime) -> WatchedSupplier:
        name = self._awards.supplier_name(supplier_code)
        if name is None:
            raise SupplierNotFoundError(supplier_code)
        existing = self._watchlist.all()
        already_watched = any(item.supplier_code == supplier_code for item in existing)
        if not already_watched and len(existing) >= MAX_WATCHED_SUPPLIERS:
            raise WatchlistFullError(f"Watchlist cannot exceed {MAX_WATCHED_SUPPLIERS} suppliers")
        self._watchlist.add(supplier_code, name, at)
        return WatchedSupplier(supplier_code, name, at)

    def remove(self, supplier_code: str) -> None:
        self._watchlist.remove(supplier_code)

    def recent_awards(self, limit: int = 50) -> list[WatchedAward]:
        watched = self._watchlist.all()
        if not watched:
            return []
        awards = self._awards.for_suppliers([item.supplier_code for item in watched])
        tenders: dict[str, TenderDetail | None] = {}
        items: list[WatchedAward] = []
        for award in awards:
            if award.tender_code not in tenders:
                tenders[award.tender_code] = self._tenders.get(award.tender_code)
            tender = tenders[award.tender_code]
            tender_name = tender.name if tender is not None else ""
            award_date = (tender.closes_at or tender.published_at) if tender is not None else None
            items.append(
                WatchedAward(
                    supplier_code=award.supplier_code,
                    supplier_name=award.supplier_name,
                    tender_code=award.tender_code,
                    tender_name=tender_name,
                    agency_name=award.agency_name,
                    amount=award.amount,
                    currency=award.currency,
                    date=award_date,
                )
            )
        dated = sorted(
            (item for item in items if item.date is not None),
            key=lambda item: (item.date or datetime.min, item.tender_code, item.supplier_code),
            reverse=True,
        )
        undated = sorted(
            (item for item in items if item.date is None),
            key=lambda item: (item.tender_code, item.supplier_code),
        )
        return (dated + undated)[:limit]
