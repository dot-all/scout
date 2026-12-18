import httpx
import pytest

from scout.adapters.sources.mercado_publico.client import MercadoPublicoSource
from scout.adapters.sources.mercado_publico.throttle import Throttle
from scout.ports.tender_source import TenderNotFoundError, TenderRecordError, TenderSourceError

TICKET = "secret-ticket"
RATE_LIMITED = {"Codigo": 10500, "Mensaje": "peticiones simultaneas"}
LISTING = {
    "Cantidad": 1,
    "Listado": [
        {"CodigoExterno": "1-1-LE26", "Nombre": "Uno", "CodigoEstado": 5, "FechaCierre": None}
    ],
}


def build_source(
    handler: httpx.MockTransport, sleeps: list[float], max_retries: int = 2
) -> MercadoPublicoSource:
    return MercadoPublicoSource(
        TICKET,
        client=httpx.Client(transport=handler),
        throttle=Throttle(0.0),
        max_retries=max_retries,
        backoff_seconds=2.0,
        sleep=sleeps.append,
    )


def test_list_active_maps_the_listing() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=LISTING))

    tenders = build_source(transport, []).list_active()

    assert [tender.code for tender in tenders] == ["1-1-LE26"]


def test_requests_carry_the_state_and_the_ticket() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=LISTING)

    build_source(httpx.MockTransport(handler), []).list_active()

    assert seen[0].url.params["estado"] == "activas"
    assert seen[0].url.params["ticket"] == TICKET


def test_rate_limit_is_retried_with_growing_pauses() -> None:
    answers = iter([429, 429, 200])

    def handler(request: httpx.Request) -> httpx.Response:
        status = next(answers)
        return httpx.Response(status, json=LISTING if status == 200 else RATE_LIMITED)

    sleeps: list[float] = []
    tenders = build_source(httpx.MockTransport(handler), sleeps).list_active()

    assert len(tenders) == 1
    assert sleeps == [2.0, 4.0]


def test_gives_up_after_the_retries_without_leaking_the_ticket() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(429, json=RATE_LIMITED))

    with pytest.raises(TenderSourceError) as raised:
        build_source(transport, []).list_active()

    assert "429" in str(raised.value)
    assert TICKET not in str(raised.value)


def test_unexpected_status_is_not_retried() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(401)

    with pytest.raises(TenderSourceError, match="401"):
        build_source(httpx.MockTransport(handler), []).list_active()

    assert len(calls) == 1


def test_transport_errors_are_retried_and_reported_without_the_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    with pytest.raises(TenderSourceError) as raised:
        build_source(httpx.MockTransport(handler), [], max_retries=1).list_active()

    assert "ConnectError" in str(raised.value)
    assert TICKET not in str(raised.value)


def test_get_detail_of_an_unknown_code_raises_not_found() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"Listado": []}))

    with pytest.raises(TenderNotFoundError):
        build_source(transport, []).get_detail("missing")


def test_a_server_error_on_a_single_record_is_reported_without_retrying() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(500, json={"Codigo": 10000, "Mensaje": "truncated"})

    with pytest.raises(TenderRecordError):
        build_source(httpx.MockTransport(handler), []).get_detail("1004-78-LE26")

    assert len(calls) == 1


def test_a_server_error_on_the_listing_is_still_retried() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(500))

    with pytest.raises(TenderSourceError) as raised:
        build_source(transport, []).list_active()

    assert not isinstance(raised.value, TenderRecordError)
