from dataclasses import replace

from scout.application.search_filters import SearchFilters
from scout.domain.tender_detail import Buyer, TenderDetail
from tests.unit.fakes import FakeRepository, make_detail


def located(code: str, agency_code: str, agency: str, region: str, commune: str) -> TenderDetail:
    detail = make_detail(code)
    buyer = Buyer(agency_code, agency, "U", region, commune)
    return replace(detail, buyer=buyer)


def make_repository() -> FakeRepository:
    repository = FakeRepository()
    for tender in (
        located("1", "10", "Municipalidad de Talca", "Región del Maule ", "Talca"),
        located("2", "10", "Municipalidad de Talca", "Región del Maule", "Talca"),
        located("3", "11", "Hospital de Linares", "Región del Maule", "Linares"),
        located("4", "12", "Municipalidad de Concepción", "Región del Biobío", "Concepción"),
        located("5", "13", "Sin comuna", "Región del Biobío", ""),
    ):
        repository.save(tender)
    return repository


def test_communes_are_sorted_by_tender_count_and_skip_empty_ones() -> None:
    options = SearchFilters(make_repository()).communes()

    assert [option.name for option in options] == ["Talca", "Concepción", "Linares"]
    assert options[0].tenders == 2
    assert options[0].region_code == "07"


def test_communes_filter_by_query_and_region() -> None:
    filters = SearchFilters(make_repository())

    assert [o.name for o in filters.communes("CONCEPCION")] == ["Concepción"]
    assert [o.name for o in filters.communes(region_codes=("07",))] == ["Talca", "Linares"]
    assert filters.communes(limit=1)[0].name == "Talca"


def test_agencies_are_searched_by_name_in_any_order() -> None:
    options = SearchFilters(make_repository()).agencies("talca municipalidad")

    assert [(option.code, option.tenders) for option in options] == [("10", 2)]


def test_agencies_without_query_list_the_biggest_first() -> None:
    options = SearchFilters(make_repository()).agencies(limit=2)

    assert options[0].code == "10"
    assert len(options) == 2


def test_the_same_commune_reported_under_several_regions_is_listed_once() -> None:
    repository = make_repository()
    for code, region in (("6", "Región del Biobío"), ("7", "Región de Los Lagos")):
        repository.save(located(code, "14", "Unidad", region, "Talca"))

    options = SearchFilters(repository).communes("talca")

    assert [(o.name, o.tenders, o.region_code) for o in options] == [("Talca", 4, "07")]
