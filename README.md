# scout

Open-source radar for Chilean public tenders: incremental ingestion, per-profile alerts and AI summaries.

> Status: early design. Nothing is implemented yet.

## Why

Small businesses lose public tenders because they do not see them in time. Scout watches Mercado Público and tells each business about the tenders that match its profile.

## Planned scope

- Incremental ingestion: poll the list of active tenders and fetch details only for new codes.
- Data layers: raw JSON in object storage, then clean tables in Postgres.
- History from the ChileCompra bulk downloads, for statistics per buying agency.
- Profiles by category, region, amount and keywords, with email alerts.
- AI summaries only for tenders that match a profile, to keep costs low.

## Data sources

- Bulk downloads: https://datos-abiertos.chilecompra.cl/descargas
- API (requires a ticket): https://www.chilecompra.cl/api/
- Compra Ágil API (beta): https://www.chilecompra.cl/2026/05/nueva-api-de-compra-agil-mejora-el-acceso-y-analisis-de-datos-de-compras-publicas/

## Configuration

Copy `.env.example` to `.env` and fill in your own API ticket. Never commit `.env`.

## License

MIT
