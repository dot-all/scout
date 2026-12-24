from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import date, datetime
from typing import Any

from scout.domain.activity import ActivityAction, ActivityEntry
from scout.domain.agency_profile import AgencyAwardSummary, rubro_product_ranges
from scout.domain.award import AgencyTotal, Award, AwardLine, SupplierTotal
from scout.domain.digest import Digest
from scout.domain.document import Document
from scout.domain.follow import Follow, FollowStatus
from scout.domain.matching import Match
from scout.domain.outcome import is_void
from scout.domain.price_benchmark import UnitPriceSample
from scout.domain.proposal import Proposal, ProposalState
from scout.domain.subscription import DigestSubscription
from scout.domain.tender import Tender
from scout.domain.tender_detail import Buyer, TenderDetail
from scout.domain.tracking import Tracking
from scout.domain.watchlist import WatchedSupplier
from scout.ports.notifier import NotificationError
from scout.ports.tender_source import TenderNotFoundError, TenderRecordError, TenderSourceError
from scout.ports.ticket_verifier import TicketCheck


def make_tender(code: str) -> Tender:
    return Tender(code=code, name=f"Tender {code}", status_code=5)


def make_detail(code: str, closes_at: datetime | None = None) -> TenderDetail:
    buyer = Buyer(agency_code="1", agency_name="Agency", unit_name="Unit", region="RM")
    return TenderDetail(
        code=code,
        name=f"Tender {code}",
        description="",
        status="Publicada",
        buyer=buyer,
        currency="CLP",
        closes_at=closes_at,
    )


class FakeSource:
    def __init__(
        self,
        codes: Sequence[str],
        missing: Sequence[str] = (),
        fail_on: str = "",
        rejected: Sequence[str] = (),
    ) -> None:
        self._codes = codes
        self._rejected = set(rejected)
        self._missing = set(missing)
        self._fail_on = fail_on
        self.detail_calls: list[str] = []

    def list_active(self) -> Sequence[Tender]:
        return [make_tender(code) for code in self._codes]

    def get_detail(self, code: str) -> TenderDetail:
        self.detail_calls.append(code)
        if code == self._fail_on:
            raise TenderSourceError("source unavailable")
        if code in self._rejected:
            raise TenderRecordError(code)
        if code in self._missing:
            raise TenderNotFoundError(code)
        return make_detail(code)


class FakeRepository:
    def __init__(self, known: Sequence[str] = ()) -> None:
        self.saved: dict[str, TenderDetail] = {code: make_detail(code) for code in known}

    def known_codes(self) -> frozenset[str]:
        return frozenset(self.saved)

    def save(self, detail: TenderDetail) -> None:
        self.saved[detail.code] = detail

    def get(self, code: str) -> TenderDetail | None:
        return self.saved.get(code)

    def list_all(self) -> Sequence[TenderDetail]:
        return list(self.saved.values())

    def list_open(self, at: datetime) -> Sequence[TenderDetail]:
        return [
            tender
            for tender in self.saved.values()
            if tender.closes_at is None or tender.closes_at >= at
        ]

    def list_void_closed(self, since: datetime, until: datetime) -> Sequence[TenderDetail]:
        return [
            tender
            for tender in self.saved.values()
            if is_void(tender.status) and tender.closes_at and since <= tender.closes_at < until
        ]

    def codes_missing_schedule(self, at: datetime) -> frozenset[str]:
        return frozenset(
            code
            for code, tender in self.saved.items()
            if tender.schedule is None and (tender.closes_at is None or tender.closes_at >= at)
        )

    def codes_missing_commune(self) -> frozenset[str]:
        return frozenset(code for code, tender in self.saved.items() if not tender.buyer.commune)

    def commune_counts(self) -> Sequence[tuple[str, str, int]]:
        counts = Counter(
            (tender.buyer.commune, tender.buyer.region)
            for tender in self.saved.values()
            if tender.buyer.commune
        )
        return [(commune, region, count) for (commune, region), count in counts.items()]

    def agency_counts(self) -> Sequence[tuple[str, str, int]]:
        counts = Counter(
            (tender.buyer.agency_code, tender.buyer.agency_name) for tender in self.saved.values()
        )
        return [(code, name, count) for (code, name), count in counts.items()]


class FakeAlertLog:
    def __init__(self) -> None:
        self.sent: dict[str, set[str]] = {}

    def sent_codes(self, recipient: str) -> frozenset[str]:
        return frozenset(self.sent.get(recipient, set()))

    def mark_sent(self, recipient: str, codes: Iterable[str], sent_at: datetime) -> None:
        self.sent.setdefault(recipient, set()).update(codes)


class FakeNotifier:
    def __init__(self, fail: bool = False) -> None:
        self.deliveries: list[tuple[str, list[str]]] = []
        self._fail = fail

    def notify(self, recipient: str, matches: Sequence[Match]) -> None:
        if self._fail:
            raise NotificationError("smtp down")
        self.deliveries.append((recipient, [found.tender.code for found in matches]))


class FakeFollowRepository:
    def __init__(self) -> None:
        self.follows: dict[str, Follow] = {}

    def set_status(self, tender_code: str, status: FollowStatus, at: datetime) -> None:
        self.follows[tender_code] = Follow(tender_code, status, at)

    def set_archived(self, tender_code: str, archived: bool | None) -> bool:
        found = self.follows.get(tender_code)
        if found is None:
            return False
        self.follows[tender_code] = replace(found, archived=archived)
        return True

    def remove(self, tender_code: str) -> None:
        self.follows.pop(tender_code, None)

    def all(self) -> Sequence[Follow]:
        return sorted(self.follows.values(), key=lambda f: f.updated_at, reverse=True)


class FakeTrackingRepository:
    def __init__(self) -> None:
        self.stored: dict[str, Tracking] = {}

    def get(self, tender_code: str) -> Tracking:
        return self.stored.get(tender_code, Tracking(tender_code))

    def save(self, tracking: Tracking, at: datetime) -> None:
        if tracking.is_empty:
            self.stored.pop(tracking.tender_code, None)
        else:
            self.stored[tracking.tender_code] = tracking

    def all(self) -> Sequence[Tracking]:
        return list(self.stored.values())


class FakeAwardRepository:
    def __init__(self, tender_product_codes: dict[str, tuple[int, ...]] | None = None) -> None:
        self.awards: list[Award] = []
        self.lines: list[AwardLine] = []
        self.tender_product_codes: dict[str, tuple[int, ...]] = (
            dict(tender_product_codes) if tender_product_codes else {}
        )

    def replace_awards(self, awards: Sequence[Award]) -> None:
        codes = {award.tender_code for award in awards}
        self.awards = [a for a in self.awards if a.tender_code not in codes] + list(awards)

    def replace_award_lines(self, lines: Sequence[AwardLine]) -> None:
        codes = {line.tender_code for line in lines}
        self.lines = [x for x in self.lines if x.tender_code not in codes] + list(lines)

    def unit_prices(self, product_code: int, since: date) -> Sequence[UnitPriceSample]:
        return [
            UnitPriceSample(x.tender_code, x.unit, x.unit_price)
            for x in self.lines
            if x.product_code == product_code and x.currency == "CLP" and x.awarded_on >= since
        ]

    def for_tender(self, tender_code: str) -> Sequence[Award]:
        return sorted(
            (a for a in self.awards if a.tender_code == tender_code), key=lambda a: -a.amount
        )

    def top_suppliers(self, agency_code: str, limit: int) -> Sequence[SupplierTotal]:
        sums: dict[tuple[str, str], list[float]] = {}
        for a in self.awards:
            if a.agency_code == agency_code and a.currency == "CLP":
                entry = sums.setdefault((a.supplier_code, a.supplier_name), [0.0, 0])
                entry[0] += a.amount
                entry[1] += 1
        ranked = sorted(sums.items(), key=lambda item: -item[1][0])[:limit]
        return [SupplierTotal(code, name, amt, int(n)) for (code, name), (amt, n) in ranked]

    def top_agencies(self, supplier_code: str, limit: int) -> Sequence[AgencyTotal]:
        sums: dict[tuple[str, str], list[float]] = {}
        for a in self.awards:
            if a.supplier_code == supplier_code and a.currency == "CLP":
                entry = sums.setdefault((a.agency_code, a.agency_name), [0.0, 0])
                entry[0] += a.amount
                entry[1] += 1
        ranked = sorted(sums.items(), key=lambda item: -item[1][0])[:limit]
        return [AgencyTotal(code, name, amt, int(n)) for (code, name), (amt, n) in ranked]

    def find_suppliers(self, query: str, limit: int) -> Sequence[SupplierTotal]:
        words = query.lower().split()
        names = {(a.supplier_code, a.supplier_name) for a in self.awards}
        found = [(c, n) for c, n in names if words and all(w in n.lower() for w in words)]
        return [SupplierTotal(c, n, 0.0, 0) for c, n in found][:limit]

    def agency_summary(
        self,
        agency_code: str,
        rubro_codes: Sequence[str] = (),
        top_limit: int = 5,
    ) -> AgencyAwardSummary | None:
        ranges = rubro_product_ranges(rubro_codes) if rubro_codes else ()
        matching = [
            a
            for a in self.awards
            if a.agency_code == agency_code
            and (
                not ranges
                or any(
                    low <= product_code <= high
                    for product_code in self.tender_product_codes.get(a.tender_code, ())
                    for low, high in ranges
                )
            )
        ]
        if not matching:
            return None
        agency_name = max(a.agency_name for a in matching)
        tenders_count = len({a.tender_code for a in matching})
        total_amount = sum(a.amount for a in matching if a.currency == "CLP")
        suppliers_count = len({a.supplier_code for a in matching})
        by_supplier: dict[str, tuple[str, float, set[str]]] = {}
        for award in matching:
            name, amount, tender_codes = by_supplier.get(
                award.supplier_code, (award.supplier_name, 0.0, set())
            )
            by_supplier[award.supplier_code] = (
                max(name, award.supplier_name),
                amount + (award.amount if award.currency == "CLP" else 0.0),
                tender_codes | {award.tender_code},
            )
        ranked = sorted(
            (
                SupplierTotal(code, name, amount, len(tender_codes))
                for code, (name, amount, tender_codes) in by_supplier.items()
            ),
            key=lambda s: (-s.tenders, -s.amount, s.supplier_code),
        )[:top_limit]
        return AgencyAwardSummary(
            agency_code=agency_code,
            agency_name=agency_name,
            awards=tenders_count,
            total_amount=total_amount,
            suppliers=suppliers_count,
            top_suppliers=tuple(ranked),
        )

    def supplier_name(self, supplier_code: str) -> str | None:
        names = [a.supplier_name for a in self.awards if a.supplier_code == supplier_code]
        return max(names) if names else None

    def for_suppliers(self, supplier_codes: Sequence[str]) -> Sequence[Award]:
        wanted = set(supplier_codes)
        return [a for a in self.awards if a.supplier_code in wanted]


class FakeWatchlistRepository:
    def __init__(self) -> None:
        self.suppliers: dict[str, WatchedSupplier] = {}

    def add(self, supplier_code: str, supplier_name: str, added_at: datetime) -> None:
        self.suppliers[supplier_code] = WatchedSupplier(supplier_code, supplier_name, added_at)

    def remove(self, supplier_code: str) -> None:
        self.suppliers.pop(supplier_code, None)

    def all(self) -> Sequence[WatchedSupplier]:
        return sorted(self.suppliers.values(), key=lambda s: s.added_at, reverse=True)


class FakeSecretStore:
    kind = "fake"

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, name: str) -> str | None:
        return self.values.get(name)

    def set(self, name: str, value: str) -> None:
        self.values[name] = value

    def delete(self, name: str) -> None:
        self.values.pop(name, None)


class FakeTicketVerifier:
    def __init__(self, result: TicketCheck = TicketCheck.VALID) -> None:
        self.result = result
        self.checked: list[str] = []

    def verify(self, ticket: str) -> TicketCheck:
        self.checked.append(ticket)
        return self.result


class FakeDocumentRepository:
    def __init__(self) -> None:
        self.stored: dict[str, Document] = {}

    def add(self, document: Document) -> None:
        self.stored[document.id] = document

    def update(self, document: Document) -> bool:
        if document.id not in self.stored:
            return False
        self.stored[document.id] = document
        return True

    def get(self, document_id: str) -> Document | None:
        return self.stored.get(document_id)

    def remove(self, document_id: str) -> None:
        self.stored.pop(document_id, None)

    def all(self) -> Sequence[Document]:
        return sorted(self.stored.values(), key=lambda d: d.name.lower())


class FakeFileStore:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def save(self, name: str, content: bytes) -> None:
        self.files[name] = content

    def read(self, name: str) -> bytes | None:
        return self.files.get(name)

    def delete(self, name: str) -> None:
        self.files.pop(name, None)


class FakeSubscriptionRepository:
    def __init__(self) -> None:
        self.subscription: DigestSubscription | None = None

    def get(self) -> DigestSubscription | None:
        return self.subscription

    def save(self, subscription: DigestSubscription) -> None:
        self.subscription = subscription

    def mark_sent(self, at: datetime) -> None:
        if self.subscription:
            self.subscription = DigestSubscription(
                self.subscription.email, self.subscription.profile, at
            )

    def delete(self) -> None:
        self.subscription = None


class FakeDigestNotifier:
    def __init__(self) -> None:
        self.sent: list[tuple[str, Digest]] = []

    def send(self, recipient: str, digest: Digest) -> None:
        self.sent.append((recipient, digest))


class FakeProfileRepository:
    def __init__(self) -> None:
        self.data: dict[str, Any] = {}

    def get(self) -> dict[str, Any]:
        return dict(self.data)

    def save(self, data: dict[str, Any], at: datetime) -> None:
        self.data = dict(data)


class FakeActivityLog:
    def __init__(self) -> None:
        self.entries: list[ActivityEntry] = []

    def record(
        self,
        at: datetime,
        username: str,
        action: ActivityAction,
        tender_code: str = "",
        detail: str = "",
    ) -> ActivityEntry:
        entry = ActivityEntry(len(self.entries) + 1, at, username, action, tender_code, detail)
        self.entries.append(entry)
        return entry

    def recent(self, limit: int = 50) -> Sequence[ActivityEntry]:
        return sorted(self.entries, key=lambda e: (e.at, e.id), reverse=True)[:limit]

    def for_tender(self, tender_code: str, limit: int = 50) -> Sequence[ActivityEntry]:
        return sorted(
            (e for e in self.entries if e.tender_code == tender_code),
            key=lambda e: (e.at, e.id),
            reverse=True,
        )[:limit]


class FakeProposalRepository:
    def __init__(self) -> None:
        self.stored: dict[str, Proposal] = {}

    def get(self, tender_code: str) -> Proposal | None:
        return self.stored.get(tender_code)

    def save(self, proposal: Proposal) -> None:
        self.stored[proposal.tender_code] = proposal

    def list(self, state: ProposalState | None = None) -> Sequence[Proposal]:
        items = [p for p in self.stored.values() if state is None or p.state == state]
        return sorted(items, key=lambda p: p.proposed_at, reverse=True)
