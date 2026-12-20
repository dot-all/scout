from dataclasses import replace
from typing import Any

import pytest

from scout.domain.matching import find_matches, match
from scout.domain.profile import Profile
from scout.domain.tender_detail import QUICK_BUY, Buyer, TenderDetail, TenderItem


def make_tender(
    name: str = "Servicio de colaciones para jardin infantil",
    region: str = "Región Metropolitana de Santiago",
    amount: float | None = 4_800_000,
    items: tuple[TenderItem, ...] = (),
    description: str = "",
) -> TenderDetail:
    return TenderDetail(
        code="1-1-LE26",
        name=name,
        description=description,
        status="Publicada",
        buyer=Buyer(agency_code="1", agency_name="Municipalidad", unit_name="U", region=region),
        currency="CLP",
        estimated_amount=amount,
        items=items,
    )


def test_empty_profile_matches_everything() -> None:
    assert match(Profile(), make_tender()) is not None


def test_keyword_matches_ignoring_case_and_accents() -> None:
    profile = Profile(keywords=("COLACIÓN",))

    found = match(profile, make_tender())

    assert found is not None
    assert found.keywords == ("COLACIÓN",)


def test_keyword_matches_the_start_of_a_word_only() -> None:
    assert match(Profile(keywords=("ion",)), make_tender()) is None


def test_keyword_is_searched_in_description_and_items() -> None:
    item = TenderItem(product_code=50000000, category="Alimentos", name="Pan amasado", quantity=10)
    tender = make_tender(name="Compra", description="entrega diaria", items=(item,))

    assert match(Profile(keywords=("pan",)), tender) is not None
    assert match(Profile(keywords=("diaria",)), tender) is not None


def test_no_keyword_hit_rejects_the_tender() -> None:
    assert match(Profile(keywords=("vigas",)), make_tender()) is None


def test_any_matching_keyword_is_enough_and_all_hits_are_reported() -> None:
    profile = Profile(keywords=("vigas", "colaciones", "jardin"))

    found = match(profile, make_tender())

    assert found is not None
    assert found.keywords == ("colaciones", "jardin")


def test_region_matches_a_fragment_of_the_official_name() -> None:
    assert match(Profile(regions=("metropolitana",)), make_tender()) is not None
    assert match(Profile(regions=("Biobío",)), make_tender()) is None


def test_any_listed_region_is_enough() -> None:
    profile = Profile(regions=("Biobío", "Metropolitana"))

    assert match(profile, make_tender()) is not None


def test_segment_matches_the_unspsc_prefix_of_any_item() -> None:
    food = TenderItem(product_code=50202301, category="Alimentos", name="Pan", quantity=1)
    tender = make_tender(items=(food,))

    assert match(Profile(segments=(50,)), tender) is not None
    assert match(Profile(segments=(42,)), tender) is None


def test_minimum_amount_rejects_smaller_tenders() -> None:
    assert match(Profile(min_amount=5_000_000), make_tender(amount=4_800_000)) is None
    assert match(Profile(min_amount=4_000_000), make_tender(amount=4_800_000)) is not None


def test_maximum_amount_rejects_larger_tenders() -> None:
    assert match(Profile(max_amount=4_000_000), make_tender(amount=4_800_000)) is None
    assert match(Profile(max_amount=5_000_000), make_tender(amount=4_800_000)) is not None


def test_excluded_words_reject_tenders_that_mention_them_in_name_or_items() -> None:
    taxi = make_tender(name="Servicio de radio taxi")
    item = TenderItem(product_code=1, category="Transporte", name="Servicios de taxi", quantity=1)
    by_item = make_tender(name="Traslados", items=(item,))
    profile = Profile(exclude_keywords=("TAXI",))

    assert match(profile, taxi) is None
    assert match(profile, by_item) is None
    assert match(profile, make_tender(name="Servicio de buses")) is not None


def test_excluded_words_are_ignored_in_the_description() -> None:
    tender = make_tender(name="Servicio de buses", description="No se aceptan taxis")

    assert match(Profile(exclude_keywords=("taxi",)), tender) is not None


def test_unknown_amount_is_not_rejected() -> None:
    assert match(Profile(min_amount=5_000_000), make_tender(amount=None)) is not None


def test_all_conditions_must_hold_together() -> None:
    profile = Profile(keywords=("colaciones",), regions=("Biobío",))

    assert match(profile, make_tender()) is None


def test_find_matches_keeps_only_the_matching_tenders() -> None:
    tenders = [make_tender(), make_tender(name="Vigas metalicas para puentes")]

    found = find_matches(Profile(keywords=("vigas",)), tenders)

    assert [m.tender.name for m in found] == ["Vigas metalicas para puentes"]


def test_a_hit_in_the_name_outranks_one_in_the_items_and_the_description() -> None:
    item = TenderItem(product_code=1, category="Transporte", name="Camion", quantity=1)
    in_name = make_tender(name="Servicio de transporte escolar")
    in_items = make_tender(name="Compra de camiones", items=(item,))
    in_description = make_tender(
        name="Equipamiento", description="incluye transporte e instalacion"
    )
    profile = Profile(keywords=("transporte",))

    found = [match(profile, tender) for tender in (in_name, in_items, in_description)]

    assert [m.scope for m in found if m] == ["name", "items", "description"]
    scores = [m.score for m in found if m]
    assert scores == sorted(scores, reverse=True)
    assert len(set(scores)) == 3


def test_more_keyword_hits_raise_the_score() -> None:
    tender = make_tender(name="Servicio de colaciones para jardin infantil")

    one = match(Profile(keywords=("colaciones",)), tender)
    two = match(Profile(keywords=("colaciones", "jardin")), tender)

    assert one is not None and two is not None
    assert two.score > one.score


def test_without_keywords_the_score_is_zero() -> None:
    found = match(Profile(), make_tender())

    assert found is not None
    assert (found.score, found.scope) == (0, "")


def make_located(agency_code: str, region: str, commune: str) -> TenderDetail:
    return TenderDetail(
        code="1-1-LE26",
        name="Servicio",
        description="",
        status="Publicada",
        buyer=Buyer(
            agency_code=agency_code,
            agency_name="Municipalidad",
            unit_name="U",
            region=region,
            commune=commune,
        ),
        currency="CLP",
    )


def test_region_code_matches_whatever_the_spelling() -> None:
    tender = make_located("1", "Región del Biobío ", "Concepción")

    assert match(Profile(region_codes=("08",)), tender) is not None
    assert match(Profile(region_codes=("13",)), tender) is None


def test_commune_matches_ignoring_case_and_accents() -> None:
    tender = make_located("1", "Región del Maule", "Constitución")

    assert match(Profile(communes=("CONSTITUCION",)), tender) is not None
    assert match(Profile(communes=("Talca",)), tender) is None


def test_tenders_without_commune_do_not_match_a_commune_filter() -> None:
    assert match(Profile(communes=("Talca",)), make_located("1", "Maule", "")) is None


def test_agency_code_matches_exactly() -> None:
    tender = make_located("6925", "Región del Maule", "Talca")

    assert match(Profile(agency_codes=("6925",)), tender) is not None
    assert match(Profile(agency_codes=("692",)), tender) is None


def test_code_filters_combine() -> None:
    tender = make_located("6925", "Región del Maule", "Talca")
    profile = Profile(region_codes=("07",), communes=("Talca",), agency_codes=("6925",))

    assert match(profile, tender) is not None
    assert match(Profile(region_codes=("07",), communes=("Linares",)), tender) is None


def make_with_item(product_code: int) -> TenderDetail:
    item = TenderItem(product_code=product_code, category="c", name="n", quantity=1)
    return make_tender(items=(item,))


def test_rubro_code_matches_every_commodity_of_that_class() -> None:
    tender = make_with_item(78111502)

    assert match(Profile(rubro_codes=("78111500",)), tender) is not None
    assert match(Profile(rubro_codes=("78111800",)), tender) is None


def test_segment_and_rubro_choices_are_alternatives() -> None:
    tender = make_with_item(78111502)

    assert match(Profile(segments=(50,), rubro_codes=("78111500",)), tender) is not None
    assert match(Profile(segments=(50,), rubro_codes=("78111800",)), tender) is None


def quick_buy(**changes: Any) -> TenderDetail:
    return replace(make_tender(**changes), code="9-1-COT26", kind=QUICK_BUY)


@pytest.mark.parametrize(
    "profile",
    [
        Profile(segments=(50,)),
        Profile(rubro_codes=("501000",)),
        Profile(communes=("Maipú",)),
        Profile(segments=(50,), communes=("Maipú",)),
    ],
)
def test_criteria_without_data_do_not_reject_a_quick_buy(profile: Profile) -> None:
    assert match(profile, quick_buy()) is not None


def test_other_criteria_still_apply_to_a_quick_buy() -> None:
    blind = Profile(segments=(50,), communes=("Maipú",))

    assert match(replace(blind, keywords=("vigas",)), quick_buy()) is None
    assert match(replace(blind, regions=("Valparaíso",)), quick_buy()) is None
    assert match(replace(blind, region_codes=("05",)), quick_buy()) is None
    assert match(replace(blind, max_amount=1_000), quick_buy()) is None
    assert match(replace(blind, exclude_keywords=("colaciones",)), quick_buy()) is None


def test_known_data_and_regular_tenders_are_still_checked() -> None:
    item = TenderItem(product_code=42000000, category="Salud", name="Camilla", quantity=1)
    tender = make_tender(items=(item,))
    located = replace(tender, buyer=replace(tender.buyer, commune="Ñuñoa"))

    assert match(Profile(segments=(50,)), tender) is None
    assert match(Profile(communes=("Maipú",)), located) is None
    assert match(Profile(segments=(50,)), make_tender()) is None
