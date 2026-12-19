"""Read-only check of the Compra Ágil API (v2): a handful of requests, structure only.

Reads COMPRA_AGIL_TICKET (or MERCADO_PUBLICO_TICKET as a fallback) from the environment
or from .env and never prints it.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL = "https://api2.mercadopublico.cl"
HEADER_HINTS = ("rate", "limit", "retry", "quota", "remaining")
VARIABLES = ("COMPRA_AGIL_TICKET", "MERCADO_PUBLICO_TICKET")


def read_env_file(path):
    values = {}
    if path.exists():
        for line in path.read_text().splitlines():
            key, separator, value = line.partition("=")
            if separator and not key.strip().startswith("#"):
                values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_ticket():
    file_values = read_env_file(Path(__file__).resolve().parent.parent / ".env")
    for name in VARIABLES:
        value = os.environ.get(name) or file_values.get(name)
        if value:
            print(f"ticket read from {name}")
            return value
    sys.exit(f"none of {', '.join(VARIABLES)} is set (use the environment or .env)")


def request(ticket, path, **params):
    url = f"{BASE_URL}{path}?{urllib.parse.urlencode(params)}" if params else BASE_URL + path
    started = time.perf_counter()
    call = urllib.request.Request(url, headers={"ticket": ticket})
    try:
        with urllib.request.urlopen(call, timeout=60) as response:
            body, status, headers = response.read(), response.status, dict(response.headers)
    except urllib.error.HTTPError as error:
        body, status, headers = error.read(), error.code, dict(error.headers)
    except urllib.error.URLError as error:
        return None, {}, b"", time.perf_counter() - started, str(error.reason)
    return status, headers, body, time.perf_counter() - started, None


def report(label, ticket, path, **params):
    status, headers, body, elapsed, error = request(ticket, path, **params)
    print(f"\n{label}: status={status} time={elapsed:.2f}s bytes={len(body)} error={error}")
    hints = {k: v for k, v in headers.items() if any(h in k.lower() for h in HEADER_HINTS)}
    print(f"  rate-related headers: {hints or 'none'}")
    if status != 200:
        print("  " + body[:300].decode("utf-8", "replace").replace(ticket, "***"))
        return None
    return json.loads(body)


def keys(value):
    return sorted(value) if isinstance(value, dict) else type(value).__name__


def main():
    ticket = load_ticket()

    listing = report("list: open", ticket, "/v2/compra-agil", estado="publicada", tamano_pagina=5)
    first_open = None
    if listing:
        payload = listing.get("payload") or {}
        print(f"  payload keys: {keys(payload)}")
        print(f"  pagination: {payload.get('paginacion')}")
        items = payload.get("items") or []
        if items:
            first_open = items[0]["codigo"]
            sample = items[0]
            print(f"  item keys: {keys(sample)}")
            for group in ("estado", "fechas", "montos", "institucion", "resumen"):
                print(f"  item.{group} keys: {keys(sample.get(group))}")

    changed = report("list: changed in the last hour", ticket, "/v2/compra-agil", ttl_cambio_ms=3600000)
    if changed:
        print(f"  pagination: {(changed.get('payload') or {}).get('paginacion')}")

    word = report("list: keyword + region", ticket, "/v2/compra-agil", q="buses", region=13, estado="publicada")
    if word:
        print(f"  pagination: {(word.get('payload') or {}).get('paginacion')}")

    if first_open:
        detail = report("detail: open", ticket, f"/v2/compra-agil/{first_open}")
        if detail:
            data = detail.get("payload") or {}
            print(f"  detail keys: {keys(data)}")
            products = data.get("productos_solicitados") or []
            print(f"  products: {len(products)}; product keys: {keys(products[0]) if products else '-'}")
            print(f"  product codes (first 3): {[p.get('codigo_producto') for p in products[:3]]}")
            print(f"  quotes so far: {len(data.get('proveedores_cotizando') or [])}")

    chosen = report("list: supplier selected", ticket, "/v2/compra-agil", estado="proveedor_seleccionado", tamano_pagina=5)
    items = ((chosen or {}).get("payload") or {}).get("items") or []
    if items:
        detail = report("detail: supplier selected", ticket, f"/v2/compra-agil/{items[0]['codigo']}")
        if detail:
            data = detail.get("payload") or {}
            quotes = data.get("proveedores_cotizando") or []
            print(f"  quotes: {len(quotes)}; quote keys: {keys(quotes[0]) if quotes else '-'}")
            if quotes:
                print(f"  quote.productos_cotizados keys: {keys((quotes[0].get('productos_cotizados') or [{}])[0])}")
            print(f"  orden_compra keys: {keys(data.get('orden_compra'))}")
            print(f"  orden_compra: {data.get('orden_compra')}")


if __name__ == "__main__":
    main()
