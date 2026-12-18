from scout.domain.catalogs import agencies, search_agencies, segment_name, segments


def test_segments_are_two_digit_codes_with_names() -> None:
    assert len(segments()) > 50
    assert all(len(segment.code) == 2 and segment.name for segment in segments())


def test_segment_name_resolves_known_and_unknown_codes() -> None:
    assert segment_name("50") == "Alimentos, bebidas y tabaco"
    assert segment_name("00") is None


def test_agency_codes_are_unique() -> None:
    codes = [agency.code for agency in agencies()]

    assert len(codes) == len(set(codes))
    assert len(codes) > 1000


def test_search_agencies_ignores_case_and_accents_and_word_order() -> None:
    by_words = {agency.code for agency in search_agencies("gendarmeria general")}
    by_other_order = {agency.code for agency in search_agencies("GENERAL Gendarmería")}

    assert "6925" in by_words
    assert by_words == by_other_order


def test_search_agencies_respects_limit_and_blank_queries() -> None:
    assert len(search_agencies("municipalidad", limit=3)) == 3
    assert search_agencies("   ") == []
    assert search_agencies("zzzz-no-existe") == []
