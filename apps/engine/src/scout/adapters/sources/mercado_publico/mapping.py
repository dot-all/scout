from collections.abc import Mapping
from datetime import datetime
from typing import Any

from scout.domain.tender import Tender
from scout.domain.tender_detail import Buyer, Schedule, TenderDetail, TenderItem

RawRecord = Mapping[str, Any]


def parse_datetime(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def parse_summary(raw: RawRecord) -> Tender:
    return Tender(
        code=raw["CodigoExterno"],
        name=raw["Nombre"],
        status_code=raw["CodigoEstado"],
        closes_at=parse_datetime(raw.get("FechaCierre")),
    )


def parse_buyer(raw: RawRecord) -> Buyer:
    return Buyer(
        agency_code=raw["CodigoOrganismo"],
        agency_name=raw["NombreOrganismo"].strip(),
        unit_name=raw["NombreUnidad"].strip(),
        region=raw["RegionUnidad"].strip(),
        commune=(raw.get("ComunaUnidad") or "").strip(),
    )


def parse_item(raw: RawRecord) -> TenderItem:
    return TenderItem(
        product_code=raw["CodigoProducto"],
        category=raw["Categoria"],
        name=raw["NombreProducto"],
        quantity=raw["Cantidad"],
    )


def parse_flag(value: object) -> bool | None:
    return {"0": False, "1": True}.get(str(value).strip()) if value is not None else None


def real_datetime(value: str | None) -> datetime | None:
    """The source fills unused dates with 1900-01-01 placeholders."""
    parsed = parse_datetime(value)
    return parsed if parsed and parsed.year > 2000 else None


def parse_schedule(raw: RawRecord) -> Schedule:
    dates = raw.get("Fechas") or {}
    return Schedule(
        visit_at=real_datetime(dates.get("FechaVisitaTerreno")),
        visit_address=(raw.get("DireccionVisita") or "").strip(),
        questions_until=real_datetime(dates.get("FechaFinal")),
        answers_at=real_datetime(dates.get("FechaPubRespuestas")),
        technical_opening_at=real_datetime(dates.get("FechaActoAperturaTecnica")),
        economic_opening_at=real_datetime(dates.get("FechaActoAperturaEconomica")),
        estimated_award_at=real_datetime(dates.get("FechaEstimadaAdjudicacion")),
        renewable=parse_flag(raw.get("EsRenovable")),
        subcontracting=parse_flag(raw.get("SubContratacion")),
    )


def parse_detail(raw: RawRecord) -> TenderDetail:
    dates = raw.get("Fechas") or {}
    return TenderDetail(
        code=raw["CodigoExterno"],
        name=raw["Nombre"],
        description=raw.get("Descripcion") or "",
        status=raw["Estado"],
        buyer=parse_buyer(raw["Comprador"]),
        currency=raw["Moneda"],
        estimated_amount=raw.get("MontoEstimado"),
        published_at=parse_datetime(dates.get("FechaPublicacion")),
        closes_at=parse_datetime(dates.get("FechaCierre")),
        items=tuple(parse_item(item) for item in raw["Items"]["Listado"]),
        schedule=parse_schedule(raw),
    )
