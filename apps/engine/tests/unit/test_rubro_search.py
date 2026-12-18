import pytest

from scout.domain.rubro_search import SYNONYMS, search_rubros


def names(query: str) -> list[str]:
    return [hit.name for hit in search_rubros(query).hits]


def test_a_word_finds_classes_and_the_whole_category() -> None:
    result = search_rubros("transporte")

    assert result.hits[0].kind == "segment"
    assert result.hits[0].name.startswith("Servicios de transporte")
    assert names("transporte")[1].startswith("Transporte")


def test_search_ignores_case_accents_and_plurals() -> None:
    assert names("TRANSPORTE aéreo") == names("transporte aereo")
    assert "Transporte aéreo de pasajeros" in names("transportes aereos")


def test_every_typed_word_must_match_somewhere() -> None:
    narrow = names("transporte aereo")

    assert narrow
    assert len(narrow) < len(names("transporte"))


def test_family_and_segment_names_are_searchable() -> None:
    hits = search_rubros("alimentos bebidas").hits

    assert any(hit.kind == "segment" for hit in hits)


def test_everyday_words_fall_back_to_synonyms() -> None:
    result = search_rubros("colaciones")

    assert result.hits
    assert {hit.reason for hit in result.hits} == {"synonym"}
    assert result.did_you_mean is None


def test_short_words_must_match_whole_words() -> None:
    result = search_rubros("buses")

    assert result.hits
    assert {hit.reason for hit in result.hits} == {"synonym"}
    assert all("buscadores" not in hit.name for hit in result.hits)


def test_food_words_lead_with_catering_not_animal_feed() -> None:
    first = search_rubros("colaciones").hits[0]

    assert first.kind == "segment" or "comedor" in first.name.lower()


def test_typos_are_corrected_with_a_suggestion() -> None:
    result = search_rubros("transpotre")

    assert result.did_you_mean == "transporte"
    assert result.hits
    assert {hit.reason for hit in result.hits} == {"similar"}


def test_unknown_words_and_blank_queries_return_nothing() -> None:
    assert search_rubros("xqzvw").hits == ()
    assert search_rubros("   ").hits == ()


def test_limit_caps_the_results() -> None:
    assert len(search_rubros("servicios", limit=5).hits) == 5


@pytest.mark.parametrize(("word", "targets"), SYNONYMS.items())
def test_every_synonym_points_at_something_in_the_catalog(
    word: str, targets: tuple[str, ...]
) -> None:
    for target in targets:
        hits = search_rubros(target).hits
        assert hits, f"{word!r} -> {target!r} finds nothing"
        assert all(hit.reason == "match" for hit in hits)
