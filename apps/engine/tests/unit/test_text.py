from scout.domain.text import normalize


def test_normalize_removes_accents_and_case() -> None:
    assert normalize("Región de ÑUBLE") == "region de nuble"


def test_normalize_collapses_whitespace() -> None:
    assert normalize("  insumos \n  clínicos ") == "insumos clinicos"
