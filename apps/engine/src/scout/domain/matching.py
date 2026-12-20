import re
from collections.abc import Iterable
from dataclasses import dataclass

from scout.domain.profile import Profile
from scout.domain.tender_detail import TenderDetail
from scout.domain.text import normalize

UNSPSC_SEGMENT_DIVISOR = 1_000_000
UNSPSC_CLASS_DIVISOR = 100


NAME_WEIGHT = 3
ITEMS_WEIGHT = 2
DESCRIPTION_WEIGHT = 1
SCOPE_BY_WEIGHT = {NAME_WEIGHT: "name", ITEMS_WEIGHT: "items", DESCRIPTION_WEIGHT: "description"}


@dataclass(frozen=True)
class Match:
    tender: TenderDetail
    keywords: tuple[str, ...]
    score: int = 0
    scope: str = ""


def keyword_weight(keyword: str, tender: TenderDetail) -> int:
    pattern = re.compile(rf"\b{re.escape(normalize(keyword))}")
    items_text = normalize(" ".join(f"{item.name} {item.category}" for item in tender.items))
    if pattern.search(normalize(tender.name)):
        return NAME_WEIGHT
    if pattern.search(items_text):
        return ITEMS_WEIGHT
    if pattern.search(normalize(tender.description)):
        return DESCRIPTION_WEIGHT
    return 0


def score_keywords(profile: Profile, tender: TenderDetail) -> tuple[tuple[str, ...], int, str]:
    weights = {keyword: keyword_weight(keyword, tender) for keyword in profile.keywords}
    hits = {keyword: weight for keyword, weight in weights.items() if weight}
    best = max(hits.values(), default=0)
    return tuple(hits), sum(hits.values()), SCOPE_BY_WEIGHT.get(best, "")


def region_matches(profile: Profile, tender: TenderDetail) -> bool:
    """A quick buy with no region cannot be judged on it, so it is kept."""
    if not profile.regions or (tender.is_quick_buy and not tender.buyer.region):
        return True
    region = normalize(tender.buyer.region)
    return any(normalize(wanted) in region for wanted in profile.regions)


def region_code_matches(profile: Profile, tender: TenderDetail) -> bool:
    if not profile.region_codes:
        return True
    return tender.buyer.region_code in profile.region_codes


def commune_matches(profile: Profile, tender: TenderDetail) -> bool:
    """A quick buy with no commune cannot be judged on it, so it is kept."""
    if not profile.communes or (tender.is_quick_buy and not tender.buyer.commune):
        return True
    wanted = {normalize(commune) for commune in profile.communes}
    return normalize(tender.buyer.commune) in wanted


def agency_matches(profile: Profile, tender: TenderDetail) -> bool:
    if not profile.agency_codes:
        return True
    return tender.buyer.agency_code in profile.agency_codes


def segment_matches(profile: Profile, tender: TenderDetail) -> bool:
    """Items must fall in a chosen category or class (both are the rubro dimension).

    A quick buy with no items cannot be judged on it, so it is kept.
    """
    if not profile.segments and not profile.rubro_codes:
        return True
    if tender.is_quick_buy and not tender.items:
        return True
    classes = {int(code) // UNSPSC_CLASS_DIVISOR for code in profile.rubro_codes}
    return any(
        item.product_code // UNSPSC_SEGMENT_DIVISOR in profile.segments
        or item.product_code // UNSPSC_CLASS_DIVISOR in classes
        for item in tender.items
    )


def amount_matches(profile: Profile, tender: TenderDetail) -> bool:
    if tender.estimated_amount is None:
        return True
    if profile.min_amount is not None and tender.estimated_amount < profile.min_amount:
        return False
    return profile.max_amount is None or tender.estimated_amount <= profile.max_amount


def is_excluded(profile: Profile, tender: TenderDetail) -> bool:
    """Unwanted words are looked up in the name and items only, never in the description,
    which often mentions other things in passing."""
    if not profile.exclude_keywords:
        return False
    text = normalize(f"{tender.name} " + " ".join(f"{i.name} {i.category}" for i in tender.items))
    return any(
        re.search(rf"\b{re.escape(normalize(word))}", text) for word in profile.exclude_keywords
    )


def match(profile: Profile, tender: TenderDetail) -> Match | None:
    keywords, score, scope = score_keywords(profile, tender)
    if profile.keywords and not keywords:
        return None
    if is_excluded(profile, tender):
        return None
    if not (
        region_matches(profile, tender)
        and region_code_matches(profile, tender)
        and commune_matches(profile, tender)
        and agency_matches(profile, tender)
        and segment_matches(profile, tender)
        and amount_matches(profile, tender)
    ):
        return None
    return Match(tender=tender, keywords=keywords, score=score, scope=scope)


def find_matches(profile: Profile, tenders: Iterable[TenderDetail]) -> list[Match]:
    return [found for tender in tenders if (found := match(profile, tender)) is not None]
