import re
from collections.abc import Iterable
from dataclasses import dataclass

from scout.domain.profile import Profile
from scout.domain.tender_detail import TenderDetail
from scout.domain.text import normalize

UNSPSC_SEGMENT_DIVISOR = 1_000_000


@dataclass(frozen=True)
class Match:
    tender: TenderDetail
    keywords: tuple[str, ...]


def searchable_text(tender: TenderDetail) -> str:
    parts = [tender.name, tender.description]
    for item in tender.items:
        parts.extend((item.name, item.category))
    return normalize(" ".join(parts))


def matched_keywords(profile: Profile, tender: TenderDetail) -> tuple[str, ...]:
    text = searchable_text(tender)
    return tuple(
        keyword
        for keyword in profile.keywords
        if re.search(rf"\b{re.escape(normalize(keyword))}", text)
    )


def region_matches(profile: Profile, tender: TenderDetail) -> bool:
    if not profile.regions:
        return True
    region = normalize(tender.buyer.region)
    return any(normalize(wanted) in region for wanted in profile.regions)


def segment_matches(profile: Profile, tender: TenderDetail) -> bool:
    if not profile.segments:
        return True
    return any(
        item.product_code // UNSPSC_SEGMENT_DIVISOR in profile.segments for item in tender.items
    )


def amount_matches(profile: Profile, tender: TenderDetail) -> bool:
    if profile.min_amount is None or tender.estimated_amount is None:
        return True
    return tender.estimated_amount >= profile.min_amount


def match(profile: Profile, tender: TenderDetail) -> Match | None:
    keywords = matched_keywords(profile, tender)
    if profile.keywords and not keywords:
        return None
    if not (
        region_matches(profile, tender)
        and segment_matches(profile, tender)
        and amount_matches(profile, tender)
    ):
        return None
    return Match(tender=tender, keywords=keywords)


def find_matches(profile: Profile, tenders: Iterable[TenderDetail]) -> list[Match]:
    return [found for tender in tenders if (found := match(profile, tender)) is not None]
