from datetime import date, datetime

from scout.domain.document import Document, expiry_clashes, expiry_state, safe_extension

TODAY = date(2026, 12, 19)


def doc(expires: date | None, name: str = "F30-1") -> Document:
    return Document("a", name, expires_on=expires)


def test_expiry_state_by_days_left() -> None:
    assert expiry_state(doc(None), TODAY) == ("none", None)
    assert expiry_state(doc(date(2027, 6, 1)), TODAY)[0] == "valid"
    assert expiry_state(doc(date(2027, 1, 10)), TODAY) == ("soon", 22)
    assert expiry_state(doc(date(2026, 12, 19)), TODAY) == ("soon", 0)
    assert expiry_state(doc(date(2026, 12, 18)), TODAY) == ("expired", -1)


def test_a_document_clashes_with_tenders_closing_after_it_expires() -> None:
    closings = {"t1": datetime(2026, 12, 30, 15), "t2": datetime(2027, 2, 1, 12)}
    documents = [doc(date(2027, 1, 10)), doc(date(2027, 6, 1), "Other"), doc(None, "None")]

    clashes = expiry_clashes(documents, closings)

    assert [(c.document.name, c.tender_codes) for c in clashes] == [("F30-1", ("t2",))]


def test_a_tender_closing_on_the_expiry_day_is_not_a_clash() -> None:
    clashes = expiry_clashes([doc(date(2026, 12, 30))], {"t1": datetime(2026, 12, 30, 23, 0)})

    assert clashes == []


def test_only_known_file_types_are_accepted() -> None:
    assert safe_extension("Certificado.PDF") == ".pdf"
    assert safe_extension("scan.jpeg") == ".jpeg"
    assert safe_extension("virus.exe") is None
    assert safe_extension("noextension") is None
