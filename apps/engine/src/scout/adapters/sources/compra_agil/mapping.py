from collections.abc import Mapping
from datetime import datetime
from typing import Any

from scout.domain.tender_detail import QUICK_BUY, Buyer, TenderDetail

RawRecord = Mapping[str, Any]


def parse_moment(value: str | None) -> datetime | None:
    if not value:
        return None
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return moment.replace(tzinfo=None) if moment.tzinfo else moment


def parse_quick_buy(raw: RawRecord) -> TenderDetail:
    dates = raw.get("fechas") or {}
    amounts = raw.get("montos") or {}
    agency = raw.get("institucion") or {}
    return TenderDetail(
        code=raw["codigo"],
        name=raw["nombre"].strip(),
        description="",
        status=(raw.get("estado") or {}).get("glosa") or "",
        buyer=Buyer(
            agency_code=str(agency.get("rut") or "").strip(),
            agency_name=(agency.get("organismo_comprador") or "").strip(),
            unit_name=(agency.get("unidad_compra") or "").strip(),
            region=(agency.get("nombre_region") or "").strip(),
        ),
        currency="CLP",
        estimated_amount=amounts.get("monto_disponible_clp"),
        published_at=parse_moment(dates.get("fecha_publicacion")),
        closes_at=parse_moment(dates.get("fecha_cierre")),
        kind=QUICK_BUY,
    )
