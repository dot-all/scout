from scout.domain.tender_detail import Buyer, TenderDetail, TenderItem


def test_tender_detail_defaults_to_no_items_and_no_amount() -> None:
    buyer = Buyer(agency_code="7383", agency_name="Hospital", unit_name="Insumos", region="RM")
    detail = TenderDetail(
        code="1000-1-LE26",
        name="Insumos clinicos",
        description="",
        status="Publicada",
        buyer=buyer,
        currency="CLP",
    )

    assert detail.items == ()
    assert detail.estimated_amount is None


def test_tender_detail_keeps_its_items() -> None:
    buyer = Buyer(agency_code="7383", agency_name="Hospital", unit_name="Insumos", region="RM")
    item = TenderItem(
        product_code=42271802, category="Equipamiento", name="Nebulizador", quantity=3
    )
    detail = TenderDetail(
        code="1000-1-LE26",
        name="Insumos clinicos",
        description="",
        status="Publicada",
        buyer=buyer,
        currency="CLP",
        items=(item,),
    )

    assert detail.items[0].product_code == 42271802


def test_buyer_exposes_the_official_region_code() -> None:
    known = Buyer(agency_code="1", agency_name="A", unit_name="U", region="Región del Biobío ")
    unknown = Buyer(agency_code="1", agency_name="A", unit_name="U", region="NA")

    assert known.region_code == "08"
    assert unknown.region_code is None
