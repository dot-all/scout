import time
from collections.abc import Callable, Sequence
from typing import Any

import httpx

from scout.adapters.sources.mercado_publico.mapping import parse_detail, parse_summary
from scout.adapters.sources.mercado_publico.throttle import Throttle
from scout.domain.tender import Tender
from scout.domain.tender_detail import TenderDetail
from scout.ports.tender_source import TenderNotFoundError, TenderRecordError, TenderSourceError

BASE_URL = "https://api.mercadopublico.cl/servicios/v1/publico/licitaciones.json"
RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
MIN_INTERVAL_SECONDS = 2.0
RECORD_ERROR_STATUS = 500


class MercadoPublicoSource:
    def __init__(
        self,
        ticket: str,
        *,
        client: httpx.Client | None = None,
        throttle: Throttle | None = None,
        max_retries: int = 4,
        backoff_seconds: float = 2.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._ticket = ticket
        self._client = client or httpx.Client(timeout=30)
        self._throttle = throttle or Throttle(MIN_INTERVAL_SECONDS)
        self._max_retries = max_retries
        self._backoff_seconds = backoff_seconds
        self._sleep = sleep

    def list_active(self) -> Sequence[Tender]:
        data = self._get(estado="activas")
        return tuple(parse_summary(raw) for raw in data.get("Listado", []))

    def get_detail(self, code: str) -> TenderDetail:
        data = self._get(record_errors=True, codigo=code)
        records = data.get("Listado") or []
        if not records:
            raise TenderNotFoundError(code)
        return parse_detail(records[0])

    def _get(self, record_errors: bool = False, **params: str) -> dict[str, Any]:
        last_failure = "no attempt made"
        for attempt in range(self._max_retries + 1):
            self._throttle.wait()
            try:
                response = self._client.get(BASE_URL, params={**params, "ticket": self._ticket})
            except httpx.TransportError as error:
                last_failure = type(error).__name__
            else:
                if response.status_code == 200:
                    return dict(response.json())
                if record_errors and response.status_code == RECORD_ERROR_STATUS:
                    raise TenderRecordError(f"record rejected by the source ({params['codigo']})")
                if response.status_code not in RETRYABLE_STATUSES:
                    raise TenderSourceError(f"unexpected status {response.status_code}")
                last_failure = f"status {response.status_code}"
            if attempt < self._max_retries:
                self._sleep(self._backoff_seconds * 2**attempt)
        raise TenderSourceError(f"source unavailable after retries ({last_failure})")
