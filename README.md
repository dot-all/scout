<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/lockup-dark.svg">
    <img src="brand/lockup.svg" alt="Scout" height="64">
  </picture>
</p>

# scout

Open-source radar for Chilean public tenders. Scout watches [Mercado Público](https://www.mercadopublico.cl), matches new tenders against a business profile and sends an alert, so small companies stop missing opportunities.

> **Status:** usable and moving fast. It runs as a desktop app, on your own server, or for a team with sign-in and roles. See the [roadmap](#roadmap).

## Download

Scout comes three ways, all with sign-in and roles available: a desktop app, a team server you run yourself from the container image, and the same server hosted by us (coming soon).

| System | File |
|---|---|
| macOS (Apple silicon) | [Scout-macos-arm64.dmg](https://github.com/dot-all/scout/releases/latest/download/Scout-macos-arm64.dmg) |
| macOS (Intel) | [Scout-macos-x64.dmg](https://github.com/dot-all/scout/releases/latest/download/Scout-macos-x64.dmg) |
| Windows 10 and 11 (64-bit) | [Scout-windows-x64-setup.exe](https://github.com/dot-all/scout/releases/latest/download/Scout-windows-x64-setup.exe) |
| Linux (x86_64), any distribution | [Scout-linux-x86_64.AppImage](https://github.com/dot-all/scout/releases/latest/download/Scout-linux-x86_64.AppImage) |
| Debian and Ubuntu (amd64) | [scout_amd64.deb](https://github.com/dot-all/scout/releases/latest/download/scout_amd64.deb) |

Each release also has a `SHA256SUMS` file to check the downloads (`shasum -a 256 -c SHA256SUMS`). All [releases](https://github.com/dot-all/scout/releases) are listed on GitHub.

The installers are not signed yet, so the system asks once before the first launch:

- **macOS:** open the disk image, drag Scout to Applications, then right click Scout and choose **Open**, and **Open** again in the dialog. On recent macOS versions, if there is no Open button, go to **System Settings > Privacy & Security** and click **Open Anyway**.
- **Windows:** if SmartScreen says it protected your PC, click **More info**, then **Run anyway**. The installer needs no administrator rights; it installs for your user and adds Scout to the Start menu. It uses the Microsoft Edge WebView2 Runtime, which Windows 10 and 11 already include; if it is missing, the installer offers the download page.
- **Linux:** the AppImage needs GTK 3 and WebKitGTK from the system (`sudo apt install libwebkit2gtk-4.1-0 gir1.2-webkit2-4.1` on Debian and Ubuntu, `webkit2gtk4.1` on Fedora). Make it executable (`chmod +x Scout-linux-x86_64.AppImage`) and run it. The `.deb` declares those packages, so `sudo apt install ./scout_amd64.deb` pulls them in.

On the first launch Scout asks how you want to use it:

- **Use only on this computer** (the default): Scout runs inside the app, with your data in the per-user folder of the system (`~/Library/Application Support/Scout`, `%APPDATA%\Scout`, `~/.local/share/scout`).
- **Connect to a team server**: enter the address of your organization's Scout server (`https://`, or `http://localhost` for testing). The window opens that server, where you sign in; users, roles and organizations come from the server and nothing runs on your computer. The app stores only the address, never passwords.

Change it later from the **Servidor > Cambiar servidor** menu or **Ajustes > Acerca de Scout**, or from a terminal with `scout desktop --server https://scout.example.com` or `scout desktop --local`.

## Run with Docker

The team server (sign-in, roles and organizations) is published as a container image for `linux/amd64` and `linux/arm64`:

```sh
docker run -d --name scout -p 8000:8000 -v scout-data:/data ghcr.io/dot-all/scout
```

Open http://localhost:8000 and create the first administrator account. Everything (database, documents, encrypted settings) lives in the `scout-data` volume. Tags: `latest`, each version (`1.2.3`, `1.2`) and each commit (`sha-…`). To put it on the internet with HTTPS, see the deployment guide in `docs/deploy.md`.

## Why

Public procurement in Chile is large and open, but small businesses lose tenders simply because they do not see them in time. The official site is built for browsing, not for being told. Scout inverts that: you describe what you sell, and it tells you what is worth bidding on.

<!-- Demo video: drop the file in docs/media (see docs/media/README.md) and link it here. -->

## What it does

- **Radar.** Active tenders and Compra Ágil purchases matched against your profile: keywords, rubros, regions, communes, agencies and amounts, with relevance ranking.
- **Mi lista.** Follow tenders in a board (to review, ready to apply, applied, won, not won), with notes, a document checklist, evaluation criteria and your own offer.
- **Deadlines.** Calendar, `.ics` export and a subscribable calendar feed, plus a weekly email digest and alerts.
- **What changed.** Extended deadlines, suspensions and amount changes on the tenders you follow.
- **History and post-mortems.** Everything you applied to, why you lost and what the data says about each buyer.
- **Buyer and supplier map.** Who buys what, from whom and for how much, built from bulk historical data, with a competitor watchlist.
- **Document vault.** Keep the certificates you need to bid, with expiry alerts and packs per tender.
- **Import and export.** CSV and Excel in both directions, with templates.
- **Teams.** `scout serve --team` adds sign-in, roles (owner, manager, analyst, viewer), several organizations per account with isolated data, a shared profile, an activity log and a propose-and-approve flow for bids.
- **Three ways to run it.** A desktop app with nothing to set up, your own machine or server, or a hosted instance. No IT team required.

A static [product mockup](docs/mockup.html) shows the original idea with fictional data.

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

You can also skip `.env`: open the **Ajustes** tab of the web page (`scout serve`) and paste the ticket there. Scout checks it against Mercado Público and stores it encrypted, in the system keychain when there is one (macOS Keychain, Windows Credential Manager, Secret Service on Linux) and otherwise in an encrypted file next to the database (`secrets.enc`, key in `secrets.key`, both readable only by you). The page never shows the stored value again, only its last four characters, and the settings endpoints answer only to requests from the same computer. A ticket in `.env` or the environment takes precedence over a stored one.

The probe prints the shape of the responses and how the API behaves under sequential requests. `.env` is git-ignored; never commit your ticket.

### Run it

```sh
cd apps/engine
uv run scout ingest --limit 100     # store the details of new active tenders
uv run scout import-bulk lic_2025-10.csv   # load a monthly open-data file, no ticket needed
uv run scout serve                  # API and web app at http://127.0.0.1:8000
uv run scout serve --team           # same, with sign-in, roles and organizations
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

### Deploying for a team

`scout serve --team` adds sign-in and roles for shared use. [docs/deploy.md](docs/deploy.md) covers Docker Compose with automatic HTTPS, a systemd alternative, backups, upgrades and a nightly-reset public demo; the example files are in [`deploy/`](deploy).

### Export and import

From **Ajustes** (under **Tus datos**) or the **Mi lista** toolbar you can export your saved list, current radar results (up to 5,000 rows), or competitor watchlist as UTF-8 CSV (comma or semicolon delimited for Spanish Excel) or Excel (`.xlsx`). Spreadsheet formula prefixes (`=`, `+`, `-`, `@`) are neutralised automatically.

To bulk-add or update follows or watched competitors without deleting existing data, upload a UTF-8 CSV (up to 1 MB and 2,000 rows) in **Ajustes → Tus datos → Importar** or via `POST /import/follows` and `POST /import/watchlist`. Both Spanish and English column headers are accepted, comma or semicolon delimiters are detected automatically, and `?apply=false` previews additions, updates, and skipped rows before applying with `?apply=true`. Templates are available at `/import/template/follows.csv` and `/import/template/watchlist.csv`.

### Move the database to another machine

The database is a single SQLite file, `apps/engine/data/scout.db`, and it is git-ignored, so a fresh clone starts empty. Either rebuild it on the new machine with `ingest` and `import-bulk`, or copy the file.

Do not copy it with `cp` while the server or an ingest is running: SQLite keeps recent writes in a side file and the copy can miss them. Make a consistent snapshot instead:

```sh
sqlite3 apps/engine/data/scout.db ".backup /path/to/scout-backup.db"
```

Place the snapshot at `apps/engine/data/scout.db` on the other machine, or pass it with `--db`. In local mode the radar profile lives in the browser, not in the database, so it does not travel with the file; in team mode it is stored per organization.

## Desktop app from source

`uv run scout desktop` opens Scout in its own window (install the extra first: `uv sync --extra desktop`). `scout desktop --self-test` starts the bundled server on a free port, checks `/health` and exits without opening a window.

To build a self-contained macOS app and disk image, run `apps/engine/packaging/build_macos.sh` from `apps/engine`; the result is `dist/Scout.app` and `dist/Scout.dmg`. The installers for every system are built by CI on each version tag; see [docs/releasing.md](docs/releasing.md).

## Data sources

- Bulk downloads: https://datos-abiertos.chilecompra.cl/descargas
- API with ticket: https://www.chilecompra.cl/api/
- Compra Ágil API (beta): https://www.chilecompra.cl/2026/05/nueva-api-de-compra-agil-mejora-el-acceso-y-analisis-de-datos-de-compras-publicas/

Scout is an independent project and is not affiliated with ChileCompra.

## Roadmap

Done:

- [x] Project skeleton with enforced layer boundaries, API probe, throttled source adapter
- [x] Incremental ingestion, profiles and matching, email alerts and weekly digest
- [x] Web app: Radar, Mi lista board, calendar, documents, history, map, settings, themes, tour
- [x] Compra Ágil as a second source
- [x] Open-data bulk files, buyer-supplier map and competitor watchlist
- [x] CSV and Excel import and export
- [x] Desktop app (macOS disk image)
- [x] Team mode: sign-in, roles, organizations, shared profile, activity log, bid approvals
- [x] Change monitor for followed tenders

Next:

- [ ] Deployment guide and container image for hosting
- [ ] Desktop installers for Windows and Linux, signing and auto-update
- [ ] Unit price benchmark per item
- [ ] Competitor tracking: "lost to X", price reference, new-award alerts
- [ ] Cash flow and guarantees, partners for joint bids, subcontracting opportunities
- [ ] Custom roles
- [ ] Public site and demo video

Details and discussion live in the [issues](https://github.com/dot-all/scout/issues).

## Contributing

Commits follow [Conventional Commits](https://www.conventionalcommits.org). Code, comments and documentation are in English; the product interface is in Spanish. Issues and pull requests are welcome.

## License

[MIT](LICENSE)
