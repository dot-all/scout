import time
from collections.abc import Callable, Sequence
from typing import Any

import httpx

from scout.adapters.sources.compra_agil.mapping import parse_quick_buy
from scout.adapters.sources.mercado_publico.throttle import Throttle
from scout.domain.tender_detail import TenderDetail
from scout.ports.quick_buy_source import PageCallback
from scout.ports.tender_source import DailyLimitError, TenderSourceError

BASE_URL = "https://api2.mercadopublico.cl/v2/compra-agil"
RETRYABLE_STATUSES = frozenset({500, 502, 503, 504})
MIN_INTERVAL_SECONDS = 1.0
PAGE_SIZE = 50
DAILY_LIMIT_STATUS = 429


class CompraAgilSource:
    def __init__(
        self,
        ticket: str,
        *,
        client: httpx.Client | None = None,
        throttle: Throttle | None = None,
        max_retries: int = 3,
        backoff_seconds: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._ticket = ticket
        self._client = client or httpx.Client(timeout=45)
        self._throttle = throttle or Throttle(MIN_INTERVAL_SECONDS)
        self._max_retries = max_retries
        self._backoff_seconds = backoff_seconds
        self._sleep = sleep

    def list_open(self, on_page: PageCallback | None = None) -> Sequence[TenderDetail]:
        found: dict[str, TenderDetail] = {}
        page = 1
        while True:
            payload = self._get(
                estado="publicada",
                tamano_pagina=PAGE_SIZE,
                numero_pagina=page,
                ordenar_por="FechaPublicacion",
            )
            for raw in payload.get("items") or []:
                record = parse_quick_buy(raw)
                found[record.code] = record
            pages = int((payload.get("paginacion") or {}).get("total_paginas") or 0)
            if on_page:
                on_page(page, pages)
            if page >= pages:
                return tuple(found.values())
            page += 1

    def _get(self, **params: str | int) -> dict[str, Any]:
        last_failure = "no attempt made"
        for attempt in range(self._max_retries + 1):
            self._throttle.wait()
            try:
                response = self._client.get(
                    BASE_URL, params=params, headers={"ticket": self._ticket}
                )
            except httpx.TransportError as error:
                last_failure = type(error).__name__
            else:
                if response.status_code == 200:
                    return dict(response.json().get("payload") or {})
                if response.status_code == DAILY_LIMIT_STATUS:
                    raise DailyLimitError("Compra Ágil daily request limit reached; try tomorrow")
                if response.status_code not in RETRYABLE_STATUSES:
                    raise TenderSourceError(f"unexpected status {response.status_code}")
                last_failure = f"status {response.status_code}"
            if attempt < self._max_retries:
                self._sleep(self._backoff_seconds * 2**attempt)
        raise TenderSourceError(f"source unavailable after retries ({last_failure})")
