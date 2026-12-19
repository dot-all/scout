from scout.domain.outcome import is_void


def test_deserted_and_revoked_tenders_are_void() -> None:
    assert is_void("Desierta (o art. 3 ó 9 Ley 19.886)")
    assert is_void("Revocada")
    assert is_void(" desierta ")


def test_other_statuses_are_not_void() -> None:
    assert not is_void("Adjudicada")
    assert not is_void("Cerrada")
    assert not is_void("Publicada")
