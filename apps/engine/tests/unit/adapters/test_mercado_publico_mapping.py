from datetime import datetime

from scout.adapters.sources.mercado_publico.mapping import parse_detail, parse_summary

RAW_DETAIL = {
    "CodigoExterno": "1000-1-LP26",
    "Nombre": "Insumos clinicos",
    "Descripcion": "Compra anual",
    "Estado": "Publicada",
    "Moneda": "CLP",
    "MontoEstimado": None,
    "Fechas": {"FechaPublicacion": "2026-12-01T16:18:39.597", "FechaCierre": "2026-12-21T16:00:00"},
    "Comprador": {
        "CodigoOrganismo": "7383",
        "NombreOrganismo": "HOSPITAL EJEMPLO ",
        "NombreUnidad": "INSUMOS CLINICOS",
        "RegionUnidad": "Region Metropolitana",
        "ComunaUnidad": " Santiago ",
        "NombreUsuario": "PERSONA EJEMPLO",
        "CargoUsuario": "EJECUTIVA",
    },
    "EmailResponsableContrato": "persona@example.com",
    "Items": {
        "Cantidad": 1,
        "Listado": [
            {
                "CodigoProducto": 42271802,
                "Categoria": "Equipamiento y suministro",
                "NombreProducto": "Nebulizadores",
                "Cantidad": 3600.0,
            }
        ],
    },
}


def test_parse_summary_reads_the_four_listing_fields() -> None:
    raw = {
        "CodigoExterno": "1000-1-LP26",
        "Nombre": "Insumos clinicos",
        "CodigoEstado": 5,
        "FechaCierre": "2026-12-21T16:00:00",
    }

    tender = parse_summary(raw)

    assert tender.code == "1000-1-LP26"
    assert tender.status_code == 5
    assert tender.closes_at == datetime(2026, 12, 21, 16, 0)


def test_parse_summary_accepts_a_missing_closing_date() -> None:
    raw = {"CodigoExterno": "1", "Nombre": "x", "CodigoEstado": 5, "FechaCierre": None}

    assert parse_summary(raw).closes_at is None


def test_parse_detail_maps_buyer_items_and_dates() -> None:
    detail = parse_detail(RAW_DETAIL)

    assert detail.buyer.agency_name == "HOSPITAL EJEMPLO"
    assert detail.buyer.commune == "Santiago"
    assert detail.items[0].product_code == 42271802
    assert detail.published_at == datetime(2026, 12, 1, 16, 18, 39, 597000)
    assert detail.estimated_amount is None


def test_parse_detail_drops_personal_contact_fields() -> None:
    detail = parse_detail(RAW_DETAIL)

    assert "persona" not in repr(detail).lower()


def test_parse_detail_tolerates_a_missing_commune() -> None:
    raw = {**RAW_DETAIL, "Comprador": {**RAW_DETAIL["Comprador"], "ComunaUnidad": None}}

    assert parse_detail(raw).buyer.commune == ""


def test_schedule_reads_dates_and_flags_and_ignores_placeholders() -> None:
    raw = {
        **RAW_DETAIL,
        "Fechas": {
            **RAW_DETAIL["Fechas"],
            "FechaFinal": "2026-12-10T17:00:00",
            "FechaPubRespuestas": "2026-12-15T12:00:00",
            "FechaVisitaTerreno": "1900-01-01T00:00:00",
            "FechaActoAperturaTecnica": "2026-12-21T16:05:00",
            "FechaEstimadaAdjudicacion": "2027-01-20T16:00:00",
        },
        "DireccionVisita": " Av. Argentina 266 ",
        "EsRenovable": 1,
        "SubContratacion": "0",
    }

    schedule = parse_detail(raw).schedule

    assert schedule is not None
    assert schedule.visit_at is None
    assert schedule.visit_address == "Av. Argentina 266"
    assert schedule.questions_until == datetime(2026, 12, 10, 17, 0)
    assert schedule.answers_at == datetime(2026, 12, 15, 12, 0)
    assert schedule.technical_opening_at == datetime(2026, 12, 21, 16, 5)
    assert schedule.economic_opening_at is None
    assert schedule.estimated_award_at == datetime(2027, 1, 20, 16, 0)
    assert schedule.renewable is True
    assert schedule.subcontracting is False
