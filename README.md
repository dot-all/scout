# scout

Open-source radar for Chilean public tenders. Scout watches [Mercado Público](https://www.mercadopublico.cl), matches new tenders against a business profile and sends an alert, so small companies stop missing opportunities.

> **Status:** early development. The domain model and the project skeleton exist; ingestion, matching and alerts are not implemented yet. See the [roadmap](#roadmap).

## Why

Public procurement in Chile is large and open, but small businesses lose tenders simply because they do not see them in time. The official site is built for browsing, not for being told. Scout inverts that: you describe what you sell, and it tells you what is worth bidding on.

## What it will do

- **Incremental ingestion.** Poll the list of active tenders and fetch the detail only for codes it has not seen, keeping request volume low.
- **Per-profile matching.** Filter by category, region, amount and keywords.
- **Daily email alerts.** The email is the main channel; the web app is for tuning the profile and reviewing history.
- **Buyer and supplier map.** See which agencies buy what, from whom and for how much, built from bulk historical data.
- **Optional AI summaries.** Summaries of tender documents only for tenders that match a profile. Scout works without them.
- **Self-hostable.** Run it hosted, as a single container, or locally with SQLite. No IT team required.

A static [product mockup](docs/mockup.html) shows the intended experience with fictional data.

## Architecture

The engine follows a light hexagonal (ports and adapters) layout. The domain knows nothing about HTTP, databases or the Mercado Público API, so sources and storage can change without touching business rules.

```mermaid
flowchart LR
  subgraph adapters
    api[Mercado Publico API]
    bulk[Bulk downloads]
    db[(SQLite / Postgres)]
    mail[Email]
    http[FastAPI routes]
  end
  subgraph core
    app[application: use cases]
    ports[ports: interfaces]
    domain[domain: Tender, Profile, matching]
  end
  api --> ports
  bulk --> ports
  db --> ports
  mail --> ports
  http --> app
  app --> ports
  app --> domain
  ports --> domain
```

Layer dependencies only point inwards. The rule is enforced in the build by [import-linter](https://import-linter.readthedocs.io).

## Tech stack

| Part | Technology |
|---|---|
| Engine | Python 3.12, FastAPI |
| Storage | SQLite by default, PostgreSQL optional |
| Web | Astro for public pages, React for the signed-in app |
| Quality | pytest, ruff, mypy (strict), import-linter |

## Repository layout

```
apps/
  engine/    Python engine (domain, application, ports, adapters)
  web/       Astro and React front end (not created yet)
scripts/     Utilities, such as the API probe
docs/        Product mockup and technical notes
```

## Getting started

Requirements: Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
cd apps/engine
uv sync
uv run pytest
uv run ruff check .
uv run mypy
uv run lint-imports
```

### Mercado Público ticket

The official API needs a personal ticket, which you can request with your Clave Única from the [API page](https://www.chilecompra.cl/api/).

```sh
cp .env.example .env
# set MERCADO_PUBLICO_TICKET in .env
python3 scripts/probe_api.py --burst 20
```

The probe prints the shape of the responses and how the API behaves under sequential requests. `.env` is git-ignored; never commit your ticket.

## Data sources

- Bulk downloads: https://datos-abiertos.chilecompra.cl/descargas
- API with ticket: https://www.chilecompra.cl/api/
- Compra Ágil API (beta): https://www.chilecompra.cl/2026/05/nueva-api-de-compra-agil-mejora-el-acceso-y-analisis-de-datos-de-compras-publicas/

Scout is an independent project and is not affiliated with ChileCompra.

## Roadmap

- [x] Project skeleton with enforced layer boundaries
- [x] `Tender` domain entity
- [ ] Measure API limits and response shapes
- [ ] Tender source port and Mercado Público adapter
- [ ] Incremental ingestion with a storage port
- [ ] Profiles and matching rules
- [ ] Email alerts
- [ ] Web app and buyer-supplier map
- [ ] Container image and one-command deployment

## Contributing

Commits follow [Conventional Commits](https://www.conventionalcommits.org). Code, comments and documentation are in English; the product interface is in Spanish. Issues and pull requests are welcome once the first release is out.

## License

[MIT](LICENSE)
