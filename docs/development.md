# Development guide

Everything a contributor or operator needs beyond the [README](../README.md).

## Architecture

The engine follows a light hexagonal (ports and adapters) layout. The domain knows nothing about HTTP, databases or the Mercado Público API, so sources and storage can change without touching business rules.

```mermaid
flowchart LR
  subgraph adapters
    api[Mercado Publico API]
    bulk[Bulk downloads]
    db[(SQLite)]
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
| Storage | SQLite |
| Web | One static HTML file served by the engine: no build step, no external requests |
| Desktop | PyInstaller app with a native window |
| Quality | pytest, ruff, mypy (strict), import-linter |

## Repository layout

```
apps/
  engine/    Python engine (domain, application, ports, adapters)
  web/       Reserved for a future public site
scripts/     Utilities, such as the API probe
docs/        Product mockup and technical notes
```

## Getting started

Requirements: Python 3.12 and [uv](https://docs.astral.sh/uv/).

```sh
cd apps/engine
uv sync                # creates the virtual environment and installs dependencies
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

You can also skip `.env`: open the **Ajustes** tab of the web page (`scout serve`) and paste the ticket there. Scout checks it against Mercado Público and stores it encrypted, in the system keychain when there is one (macOS Keychain, Windows Credential Manager, Secret Service on Linux) and otherwise in an encrypted file next to the database (`secrets.enc`, key in `secrets.key`, both readable only by you). The page never shows the stored value again, only its last four characters, and the settings endpoints answer only to a signed-in owner or manager. A ticket in `.env` or the environment takes precedence over a stored one.

The probe prints the shape of the responses and how the API behaves under sequential requests. `.env` is git-ignored; never commit your ticket.

### Run it

```sh
cd apps/engine
uv run scout ingest --limit 100     # store the details of new active tenders
uv run scout import-bulk lic_2025-10.csv   # load a monthly open-data file, no ticket needed
uv run scout serve                  # API and web app at http://127.0.0.1:8000, with sign-in
uv run scout serve --team           # same, as a shared server (any host name, organization asked at setup)
uv run scout alert --to you@example.com --keyword colaciones --dry-run
```

Monthly tender files come from the open-data portal (no ticket, about 16 MB zipped):

```sh
curl -fLO https://transparenciachc.blob.core.windows.net/lic-da/2025-10.zip
unzip 2025-10.zip        # produces lic_2025-10.csv
uv run scout import-bulk lic_2025-10.csv
```

A month loads in a couple of seconds, including who won each tender (supplier trade name and awarded amount, never tax ids). Tenders already stored are skipped, so it is safe to rerun. Very recent months can be missing or empty while the portal regenerates them.

`alert` prints the email without sending it when `--dry-run` is set. To send for real, set `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD` (and optionally `SMTP_PORT` and `SMTP_FROM`) in `.env`. Each tender is emailed to a recipient only once, so the command is safe to schedule daily.

The weekly summary uses the same profile options and the same SMTP settings:

```bash
uv run scout digest --to you@example.com --keyword colaciones --dry-run
```

It lists the best tenders published in the last 7 days and the deadlines in the next 7 days of the ones you follow. Schedule it weekly with `cron` or `launchd`; it sends nothing when there is nothing to report.

You can also subscribe from **Ajustes** in the web app: it saves your email and the profile you have at that moment, and the mail server (stored encrypted, unless `SMTP_*` are in `.env`). While `scout serve` runs it sends the digest once a week; without the server, run `uv run scout digest --subscribed` from `cron`. Unsubscribe with one button in the same card.

To try the emails without sending any, run a local mail catcher such as Mailpit (`brew install mailpit`, then `mailpit`) and set the mail server to `localhost`, port `1025`, any sender. Scout skips the encrypted upgrade for `localhost` only, and the messages show up at http://localhost:8025.

The deadlines of the tenders you follow can also be a subscribed calendar: in **Ajustes** create the secret link and add it to your calendar app as a calendar by URL. Apple Calendar and Outlook on the same computer read it as is; Google Calendar can only read it if Scout is reachable from the internet (for example through a tunnel). Generating a new link disables the old one.

### Sign-in

Sign-in is always required. The first time the page opens on a database without accounts (a new one, or one from a version without sign-in, whose data is kept), it asks you to create your account, which becomes the owner. You stay signed in for 7 days, or until 24 hours pass without using Scout. If you forget the password, `uv run scout reset-owner-password --username NAME` prints a one-time password.

For a quick throwaway run, such as a demo recording on sample data, `SCOUT_INSECURE_NO_AUTH=1 uv run scout serve` turns sign-in off. It must be in the process environment (not `.env`), prints a warning and shows a red banner in the page; anything that can reach the port can then read and change everything, so never use it with your real database. Tests build the app with `create_app(..., insecure_no_auth=True)` or `build_app(..., insecure=True)`, and the tests in `tests/unit/adapters/test_always_sign_in.py` cover the default. See [docs/access.md](access.md) for what stays open without a session.

### Opening animation

The page plays a short brand intro (about 1.6 s: the beam opens on the mark, reveals the point and the name joins) the first time it opens in a browsing session; reloads in the same tab, and in-app navigation, open straight away. Any key, click or tap skips it, and with "reduce motion" turned on in the system it becomes a short fade. It never delays the page: the interface loads underneath, and the overlay hides itself with CSS even if a script fails.

For automated browser checks, screenshots and recordings, turn it off with the `?intro=0` URL parameter or with `localStorage.setItem("scout.intro", "off")`. `?intro=1` plays it again on demand, which helps when tuning it.

### Deploying for a team

`scout serve --team` runs Scout as a shared server; [docs/access.md](access.md) explains roles, permissions, first sign-in and recovery. [docs/deploy.md](docs/deploy.md) covers Docker Compose with automatic HTTPS, a systemd alternative, backups, upgrades and a nightly-reset public demo; the example files are in [`deploy/`](deploy).

### Export and import

From **Ajustes** (under **Tus datos**) or the **Mi lista** toolbar you can export your saved list, current opportunities (up to 5,000 rows), or competitor watchlist as UTF-8 CSV (comma or semicolon delimited for Spanish Excel) or Excel (`.xlsx`). Spreadsheet formula prefixes (`=`, `+`, `-`, `@`) are neutralised automatically.

To bulk-add or update follows or watched competitors without deleting existing data, upload a UTF-8 CSV (up to 1 MB and 2,000 rows) in **Ajustes → Tus datos → Importar** or via `POST /import/follows` and `POST /import/watchlist`. Both Spanish and English column headers are accepted, comma or semicolon delimiters are detected automatically, and `?apply=false` previews additions, updates, and skipped rows before applying with `?apply=true`. Templates are available at `/import/template/follows.csv` and `/import/template/watchlist.csv`.

### Move the database to another machine

The database is a single SQLite file, `apps/engine/data/scout.db`, and it is git-ignored, so a fresh clone starts empty. Either rebuild it on the new machine with `ingest` and `import-bulk`, or copy the file.

Do not copy it with `cp` while the server or an ingest is running: SQLite keeps recent writes in a side file and the copy can miss them. Make a consistent snapshot instead:

```sh
sqlite3 apps/engine/data/scout.db ".backup /path/to/scout-backup.db"
```

Place the snapshot at `apps/engine/data/scout.db` on the other machine, or pass it with `--db`. The business profile is stored per organization in the database, so it travels with the file (versions without sign-in kept it in the browser; it moves to the server at the first sign-in).

## Desktop app from source

`uv run scout desktop` opens Scout in its own window (install the extra first: `uv sync --extra desktop`). `scout desktop --self-test` starts the bundled server on a free port with a throwaway database, checks `/health`, that it asks to create the owner and that data answers 401 without a session, and exits without opening a window. The window shows the same sign-in screen as the browser. The local server prefers port 47294 (`SCOUT_DESKTOP_PORT` overrides it) so the window keeps the same address between launches, and falls back to a free port when that one is taken. `scout desktop --reset-owner-password NAME` (in the installed app, `Scout --reset-owner-password NAME`) resets the owner's password on the desktop database.

To build a self-contained macOS app and disk image, run `apps/engine/packaging/build_macos.sh` from `apps/engine`; the result is `dist/Scout.app` and `dist/Scout.dmg`. The installers for every system are built by CI on each version tag; see [docs/releasing.md](docs/releasing.md).

## Data sources

- Bulk downloads: https://datos-abiertos.chilecompra.cl/descargas
- API with ticket: https://www.chilecompra.cl/api/
- Compra Ágil API (beta): https://www.chilecompra.cl/2026/05/nueva-api-de-compra-agil-mejora-el-acceso-y-analisis-de-datos-de-compras-publicas/

Scout is an independent project and is not affiliated with ChileCompra.
