import argparse
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL = "https://api.mercadopublico.cl/servicios/v1/publico/licitaciones.json"
HEADER_HINTS = ("rate", "limit", "retry", "quota", "remaining")


def load_ticket():
    ticket = os.environ.get("MERCADO_PUBLICO_TICKET")
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if not ticket and env_file.exists():
        for line in env_file.read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "MERCADO_PUBLICO_TICKET":
                ticket = value.strip().strip('"').strip("'")
    if not ticket:
        sys.exit("MERCADO_PUBLICO_TICKET is not set (use the environment or .env)")
    return ticket


def request(ticket, **params):
    query = urllib.parse.urlencode({**params, "ticket": ticket})
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(f"{BASE_URL}?{query}", timeout=30) as response:
            body = response.read()
            status, headers = response.status, dict(response.headers)
    except urllib.error.HTTPError as error:
        body, status, headers = error.read(), error.code, dict(error.headers)
    except urllib.error.URLError as error:
        return None, {}, b"", time.perf_counter() - started, str(error.reason)
    return status, headers, body, time.perf_counter() - started, None


def redact(text, ticket):
    return text.replace(ticket, "***")


def describe_list(ticket):
    status, headers, body, elapsed, error = request(ticket, estado="activas")
    print(f"list(active): status={status} time={elapsed:.2f}s bytes={len(body)} error={error}")
    hints = {k: v for k, v in headers.items() if any(h in k.lower() for h in HEADER_HINTS)}
    print(f"rate-related headers: {hints or 'none'}")
    if status != 200:
        print(redact(body[:300].decode("utf-8", "replace"), ticket))
        return None
    data = json.loads(body)
    items = data.get("Listado", [])
    print(f"top-level keys: {sorted(data)}")
    print(f"items: {len(items)} (reported count: {data.get('Cantidad')})")
    if items:
        print(f"list item keys: {sorted(items[0])}")
    return items


def describe_detail(ticket, code):
    status, _, body, elapsed, error = request(ticket, codigo=code)
    print(f"detail({code}): status={status} time={elapsed:.2f}s bytes={len(body)} error={error}")
    if status != 200:
        print(redact(body[:300].decode("utf-8", "replace"), ticket))
        return
    item = json.loads(body).get("Listado", [{}])[0]
    print(f"detail keys: {sorted(item)}")
    for key in item:
        if any(word in key.lower() for word in ("document", "adjunto", "archivo", "bases")):
            print(f"possible documents field: {key}")


def burst(ticket, code, count, delay):
    print(f"\nburst: {count} sequential detail requests, {delay}s apart")
    times, statuses = [], {}
    for index in range(count):
        time.sleep(delay)
        status, _, body, elapsed, _ = request(ticket, codigo=code)
        statuses[status] = statuses.get(status, 0) + 1
        times.append(elapsed)
        if status != 200:
            print(f"stopped at request {index + 1}: status={status}")
            print(redact(body[:300].decode("utf-8", "replace"), ticket))
            break
    print(f"statuses: {statuses}")
    print(f"latency: median={statistics.median(times):.2f}s max={max(times):.2f}s")


def main():
    parser = argparse.ArgumentParser(description="Probe the Mercado Publico API.")
    parser.add_argument("--burst", type=int, default=0, help="number of sequential detail requests")
    parser.add_argument("--delay", type=float, default=1.0, help="seconds between burst requests")
    args = parser.parse_args()
    ticket = load_ticket()
    items = describe_list(ticket)
    if not items:
        return
    code = items[0]["CodigoExterno"]
    describe_detail(ticket, code)
    if args.burst:
        burst(ticket, code, args.burst, args.delay)


if __name__ == "__main__":
    main()
