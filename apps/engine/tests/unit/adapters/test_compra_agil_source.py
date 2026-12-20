import httpx
import pytest

from scout.adapters.sources.compra_agil.client import CompraAgilSource
from scout.adapters.sources.compra_agil.mapping import parse_quick_buy
from scout.adapters.sources.mercado_publico.throttle import Throttle
from scout.domain.tender_detail import QUICK_BUY
from scout.ports.tender_source import TenderSourceError

RAW = {
    "codigo": "1383-220-COT26",
    "nombre": " Asiento clínico ",
    "estado": {"id_estado": 2, "codigo": "publicada", "glosa": "Publicada"},
    "fechas": {
        "fecha_publicacion": "2026-12-20 13:05",
        "fecha_cierre": "2026-12-21 14:00",
        "fecha_ultimo_cambio": "2026-12-20T13:10:00.910Z",
    },
    "montos": {"moneda": "CLP", "monto_disponible": 205000, "monto_disponible_clp": 205000},
    "institucion": {
        "organismo_comprador": "HOSPITAL VILCUN",
        "rut": "61.602.242-3",
        "unidad_compra": "Hospital Vilcún",
        "region": 9,
        "nombre_region": "Región de la Araucanía ",
    },
}


def page(items: list[dict[str, object]], number: int, total: int) -> httpx.Response:
    body = {
        "success": "OK",
        "payload": {
            "items": items,
            "paginacion": {"numero_pagina": number, "total_paginas": total},
        },
    }
    return httpx.Response(200, json=body)


def build_source(
    handler: httpx.MockTransport, sleeps: list[float] | None = None, max_retries: int = 2
) -> CompraAgilSource:
    return CompraAgilSource(
        "secret-ticket",
        client=httpx.Client(transport=handler),
        throttle=Throttle(0.0),
        max_retries=max_retries,
        backoff_seconds=1.0,
        sleep=(sleeps if sleeps is not None else []).append,
    )


def test_a_record_maps_to_a_quick_buy_tender() -> None:
    record = parse_quick_buy(RAW)

    assert record.kind == QUICK_BUY
    assert record.is_quick_buy
    assert record.name == "Asiento clínico"
    assert record.estimated_amount == 205000
    assert record.closes_at is not None and record.closes_at.day == 21
    assert record.buyer.agency_code == "61.602.242-3"
    assert record.buyer.region == "Región de la Araucanía"
    assert record.buyer.region_code == "09"


def test_listing_walks_every_page_and_sends_the_ticket_header() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        number = int(request.url.params["numero_pagina"])
        return page([{**RAW, "codigo": f"{number}-1-COT26"}], number, 2)

    records = build_source(httpx.MockTransport(handler)).list_open()

    assert [r.code for r in records] == ["1-1-COT26", "2-1-COT26"]
    assert all(request.headers["ticket"] == "secret-ticket" for request in seen)
    assert seen[0].url.params["estado"] == "publicada"
    assert seen[0].url.params["tamano_pagina"] == "50"


def test_progress_is_reported_per_page() -> None:
    progress: list[tuple[int, int]] = []
    transport = httpx.MockTransport(
        lambda request: page([RAW], int(request.url.params["numero_pagina"]), 2)
    )

    build_source(transport).list_open(lambda done, total: progress.append((done, total)))

    assert progress == [(1, 2), (2, 2)]


def test_an_empty_listing_is_fine() -> None:
    transport = httpx.MockTransport(lambda request: page([], 1, 0))

    assert build_source(transport).list_open() == ()


def test_gateway_errors_are_retried_with_backoff() -> None:
    calls: list[int] = []
    sleeps: list[float] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(504) if len(calls) < 3 else page([RAW], 1, 1)

    records = build_source(httpx.MockTransport(handler), sleeps).list_open()

    assert len(records) == 1
    assert sleeps == [1.0, 2.0]


def test_the_daily_limit_stops_without_retrying() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(429)

    with pytest.raises(TenderSourceError, match="daily"):
        build_source(httpx.MockTransport(handler)).list_open()

    assert len(calls) == 1


def test_persistent_failures_raise_after_retries() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(504))

    with pytest.raises(TenderSourceError, match="after retries"):
        build_source(transport).list_open()
