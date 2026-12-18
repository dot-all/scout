from dataclasses import FrozenInstanceError
from datetime import datetime

import pytest

from scout.domain.tender import Tender


def test_tender_keeps_its_fields() -> None:
    closes_at = datetime(2026, 12, 30, 15, 0)
    tender = Tender(
        code="1000-1-LE26", name="Servicio de colaciones", status_code=5, closes_at=closes_at
    )

    assert tender.code == "1000-1-LE26"
    assert tender.closes_at == closes_at


def test_tender_is_immutable() -> None:
    tender = Tender(code="1000-1-LE26", name="Servicio de colaciones", status_code=5)

    with pytest.raises(FrozenInstanceError):
        tender.name = "Otro"  # type: ignore[misc]
